"""Bounded per-topic queues, non-destructive subscribers, delayed delivery and TTL."""
from collections import deque
import heapq
import random
import math
from .config import TOPICS, QUEUE_CAPACITY
from .contracts import Message, Drop, Payload, freeze, validate_payload

class Bus:
    def __init__(self, on_publish=None, on_drop=None, *, seed=0, delay_ms=0, jitter_ms=0, capacity=QUEUE_CAPACITY, enforce_ttl=True):
        if any(type(x) is not int or x < 0 for x in (delay_ms,jitter_ms)):
            raise ValueError('delay and jitter must be nonnegative integers')
        if type(capacity) is not int or capacity < 1:
            raise ValueError('capacity must be positive')
        self._queues = {t: deque() for t in TOPICS}
        self._pending = {t: [] for t in TOPICS}
        self._seq = {t: 0 for t in TOPICS}
        self._clock = 0
        self._rng = {topic: random.Random(f"{seed}:{topic}") for topic in TOPICS}
        self.enforce_ttl = enforce_ttl
        self.delay_ms, self.jitter_ms = delay_ms, jitter_ms
        self.capacity = capacity
        self.drops = []
        self.published = 0
        self.published_by_topic = {t:0 for t in TOPICS}
        self.delivery_latencies_ms = []
        self.on_publish, self.on_drop = on_publish, on_drop

    def publish(self, topic: str, sender: str, payload: Payload, confidence: float,
                t_ms: int, deliver_ms: int | None = None) -> Message:
        spec = TOPICS[topic]
        if sender != spec.publisher:
            raise ValueError(f'{sender} cannot publish {topic}')
        if isinstance(confidence,bool) or not isinstance(confidence,(int,float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError('confidence outside [0,1]')
        if type(t_ms) is not int or t_ms < 0:
            raise ValueError('invalid timestamp')
        if deliver_ms is None:
            if any(type(x) is not int or x < 0 for x in (self.delay_ms,self.jitter_ms)):
                raise ValueError('delay and jitter must be nonnegative integers')
            delay = max(0, self.delay_ms + self._rng[topic].randint(-self.jitter_ms,self.jitter_ms))
            deliver_ms = t_ms + delay
        if type(deliver_ms) is not int or deliver_ms < t_ms:
            raise ValueError('delivery precedes publication')
        validate_payload(topic, payload)
        immutable = freeze(payload)
        self._seq[topic] += 1
        msg = Message(topic,sender,self._seq[topic],t_ms,confidence,spec.ttl_ms,immutable,deliver_ms)
        self.published += 1
        self.published_by_topic[topic] += 1
        if deliver_ms <= self._clock:
            self._deliver(msg,self._clock)
        else:
            pending = self._pending[topic]
            if len(pending) >= self.capacity:
                self._drop(msg,self._clock,'pending overflow')
            else:
                heapq.heappush(pending,(deliver_ms,msg.seq,msg))
        return msg

    def _deliver(self,msg,now):
        self.delivery_latencies_ms.append(now-msg.t_ms)
        if self.enforce_ttl and msg.expired(now):
            self._drop(msg,now,'on delivery')
            return
        q = self._queues[msg.topic]
        if not self.enforce_ttl and msg.topic != 'hazard.event':
            # Latest periodic state remains readable indefinitely without TTL.
            # Coalesce superseded state rather than filling memory with obsolete
            # history; timestamp ordering still rejects replacing newer state.
            if not q or (msg.t_ms,msg.seq) >= (q[-1].t_ms,q[-1].seq):
                q.clear(); q.append(msg)
            if self.on_publish:
                self.on_publish(msg)
            return
        if len(q) >= self.capacity:
            self._drop(q.popleft(),now,'queue overflow')
        q.append(msg)
        if self.on_publish:
            self.on_publish(msg)

    def advance(self,now):
        if now < self._clock:
            raise ValueError('bus time reversed')
        if now == self._clock:
            return
        self._clock = now
        for topic,pending in self._pending.items():
            while pending and pending[0][0] <= now:
                _,_,msg = heapq.heappop(pending)
                self._deliver(msg,msg.deliver_ms)
        if not self.enforce_ttl:
            return
        # Superseded periodic state expires normally; only latest stale state
        # and event expiry are logged. Events stay available to all subscribers.
        for topic,q in self._queues.items():
            newest = max(q,key=lambda m:(m.t_ms,m.seq),default=None)
            keep = deque()
            for msg in q:
                if self.enforce_ttl and msg.expired(now):
                    if topic == 'hazard.event' or msg is newest:
                        self._drop(msg,now,'on expiry')
                else:
                    keep.append(msg)
            self._queues[topic] = keep

    def latest(self,topic,now_ms):
        self.advance(now_ms)
        return max(self._queues[topic],key=lambda m:(m.t_ms,m.seq),default=None)

    def events(self,topic,now_ms,after_seq=0):
        self.advance(now_ms)
        return tuple(sorted((m for m in self._queues[topic] if m.seq>after_seq),key=lambda m:m.seq))

    def active(self,now_ms):
        self.advance(now_ms)
        return [m for q in self._queues.values() if (m:=max(q,key=lambda x:(x.t_ms,x.seq),default=None)) is not None]

    @property
    def ttl_drop_count(self):
        return sum(d.where in ('on expiry','on delivery') for d in self.drops)

    def _drop(self,msg,now,where):
        d=Drop(msg.topic,msg.seq,msg.sender,max(0,msg.age(now)),msg.ttl_ms,now,where)
        self.drops.append(d)
        if self.on_drop:
            self.on_drop(d)

class AgentBus:
    """Scoped port: sender identity fixed by engine, no world/engine reference."""
    __slots__ = ('__bus','__agent')
    def __init__(self,bus,agent):
        self.__bus,self.__agent=bus,agent
    def publish(self,topic,sender,payload,confidence,t_ms):
        if sender != self.__agent:
            raise ValueError('sender mismatch')
        return self.__bus.publish(topic,sender,payload,confidence,t_ms)
    def latest(self,topic,now_ms):
        return self.__bus.latest(topic,now_ms)
    def events(self,topic,now_ms,after_seq=0):
        return self.__bus.events(topic,now_ms,after_seq)
