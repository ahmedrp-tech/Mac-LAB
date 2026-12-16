from ..config import AGENT_SPECS
from ..bus import AgentBus
from ..sensors import SensorSnapshot

class Agent:
    id = ''
    phase_ms = 0
    def __init__(self):
        self.spec=AGENT_SPECS[self.id]
        self.period_ms=round(1000/self.spec.hz)
        self.alive=True
    def due(self,now):
        return now>=self.phase_ms and (now-self.phase_ms)%self.period_ms==0
    def step(self, sensors: SensorSnapshot, bus: AgentBus, now: int):
        raise NotImplementedError
