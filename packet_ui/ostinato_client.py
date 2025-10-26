import os
import time
from typing import Dict

# Toggle mock mode automatically if ostinato package is missing or OSTINATO_ENABLED is "0"
OSTINATO_ENABLED = os.environ.get("OSTINATO_ENABLED", "1") not in ("0","false","False")

try:
    if OSTINATO_ENABLED:
        from ostinato.core import DroneProxy, ost_pb
        from ostinato.protocols.mac_pb2 import mac
        from ostinato.protocols.ip4_pb2 import ip4
        from ostinato.protocols.udp_pb2 import udp
        from ostinato.protocols.tcp_pb2 import tcp
        from ostinato.protocols.icmp_pb2 import icmp
    else:
        raise ImportError("OSTINATO disabled by env")
except Exception:
    DroneProxy = None  # type: ignore

class PacketEngine:
    """
    Thin wrapper around Ostinato DroneProxy with a safe mock fallback.
    """
    def __init__(self, host="127.0.0.1", port=None):
        self.mock = DroneProxy is None
        self.host = host
        self._streams: Dict[str, Dict] = {}
        if not self.mock:
            self.drone = DroneProxy(host)
            self.drone.connect()
            self.ports = self.drone.getPortIdList()
            if not self.ports:
                raise RuntimeError("No Ostinato ports available. Start ostinato-server with a usable NIC.")
            self.port_id = self.ports[0]
        else:
            self.drone = None
            self.port_id = None

    # ---- public API ----
    def start_stream(self, spec: dict) -> dict:
        name = spec["stream_name"]
        if self.mock:
            # simulate start
            self._streams[name] = {"start": time.time(), "pps": int(spec["pps"]), "sent": 0, "running": True}
            return {"status":"success","message":f"[MOCK] stream '{name}' started"}
        # real ostinato path
        stream_cfg = ost_pb.StreamConfigList()
        stream = stream_cfg.stream.add()
        stream.port_id.CopyFrom(self.port_id)
        stream.core.name = name
        stream.core.is_enabled = True

        # Build L2/3/4
        mac_layer = stream.protocol.add()
        mac_layer.protocol_id.id = ost_pb.Protocol.kMacFieldNumber
        mac(mac_layer.field.add()).src_mac = "02:00:00:00:00:01"
        mac(mac_layer.field.add()).dst_mac = "ff:ff:ff:ff:ff:ff"

        ip_layer = stream.protocol.add()
        ip_layer.protocol_id.id = ost_pb.Protocol.kIp4FieldNumber
        ip4(ip_layer.field.add()).src_ip = spec["src_ip"]
        ip4(ip_layer.field.add()).dst_ip = spec["dst_ip"]
        # TTL, DSCP optional (skipped here for brevity)

        proto = spec["protocol"].lower()
        if proto in ("udp","tcp"):
            l4 = stream.protocol.add()
            if proto == "udp":
                l4.protocol_id.id = ost_pb.Protocol.kUdpFieldNumber
                udp(l4.field.add()).src_port = int(spec["src_port"])
                udp(l4.field.add()).dst_port = int(spec["dst_port"])
            else:
                l4.protocol_id.id = ost_pb.Protocol.kTcpFieldNumber
                tcp(l4.field.add()).src_port = int(spec["src_port"])
                tcp(l4.field.add()).dst_port = int(spec["dst_port"])
                # flags optional
        elif proto == "icmp":
            l4 = stream.protocol.add()
            l4.protocol_id.id = ost_pb.Protocol.kIcmpFieldNumber
            icmp(l4.field.add()).type = int(spec.get("icmp_type",8))
            icmp(l4.field.add()).code = int(spec.get("icmp_code",0))

        # Apply config and start
        self.drone.modifyStream(stream_cfg)
        self.drone.startTransmit([self.port_id])
        self._streams[name] = {"start": time.time(), "pps": int(spec["pps"]), "sent": 0, "running": True}
        return {"status":"success","message":f"stream '{name}' started"}

    def stop_stream(self, name: str) -> dict:
        if self.mock:
            st = self._streams.get(name)
            if not st or not st.get("running"):
                return {"status":"failure","message":f"[MOCK] stream '{name}' not running"}
            st["running"] = False
            return {"status":"success","message":f"[MOCK] stream '{name}' stopped"}

        # For simplicity, stop all on the selected port
        self.drone.stopTransmit([self.port_id])
        st = self._streams.get(name)
        if st:
            st["running"] = False
        return {"status":"success","message":f"stream '{name}' stopped"}

    def get_stats(self, name: str) -> dict:
        st = self._streams.get(name)
        if not st:
            return {"status":"failure","message":f"stream '{name}' not found"}
        if self.mock:
            if st["running"]:
                elapsed = time.time() - st["start"]
                st["sent"] = int(elapsed * st["pps"])
                return {"status":"success","name":name,"running":True,"pps":st["pps"],"sent":st["sent"],"elapsed":int(elapsed)}
            else:
                return {"status":"success","name":name,"running":False,"pps":st["pps"],"sent":st["sent"],"elapsed":int(time.time()-st["start"])}

        # Real stats: fetch from drone (simplified placeholder)
        # In practice, read stats via drone API per-port/stream.
        elapsed = int(time.time() - st["start"])
        return {"status":"success","name":name,"running":st.get("running", False),"pps":st["pps"],"sent":st["sent"],"elapsed":elapsed}

