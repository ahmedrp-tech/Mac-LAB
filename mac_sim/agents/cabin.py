from .base import Agent

class CabinAgent(Agent):
    id = "CAB"

    def step(self, w, bus, now: int) -> None:
        dec = bus.latest("safety.decision", now)
        lim = bus.latest("limits.envelope", now)
        plan = bus.latest("plan.proposal", now)
        ac_kw = w.ac_kw
        hud, voice, lights, soft = "", "", False, None
        if dec and dec.payload["veto"]:
            hud, lights = "Hazard ahead, braking", True
        if plan and plan.payload.get("reroute"):
            eta = plan.payload["eta_s"]
            voice = f"Rerouting around closure, +{eta // 60}:{eta % 60:02d}"
        if lim and lim.payload["reason"] == "thermal":
            hud = "Battery limit reached. Slowing to 100 km/h."
            soft = {"v_kmh": 90.0, "why": "smoother ride"}       # a comfort wish, never a command
            if plan and plan.payload.get("rest_area_km"):
                hud += f" Rest stop in {plan.payload['rest_area_km']} km."
                if lim.payload["ac_shed_kw"] > 0:                 # driver informed first, then shed A/C
                    ac_kw = max(0.0, 1.2 - lim.payload["ac_shed_kw"])
        bus.publish("cabin.advisory", "CAB", {"hud": hud, "voice": voice, "hazard_lights": lights,
                                              "soft_pref": soft, "ac_kw": ac_kw}, 0.9, now)
