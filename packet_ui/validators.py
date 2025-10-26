import re

_IP_RE = re.compile(r"^(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)$")

def _ok(cond, field, msg, errors):
    if not cond:
        errors.append({"field": field, "message": msg})

def validate_packet_spec(spec: dict) -> dict:
    """
    Validate the JSON spec for the basic L3/L4 packet builder.

    Expected keys:
      stream_name: str
      src_ip: str(IPv4)
      dst_ip: str(IPv4)
      protocol: 'tcp'|'udp'|'icmp'
      pps: int (1..10_000_000)
      duration: int (0..3600)  (0 = continuous)
      repeat: bool
      For tcp/udp: src_port, dst_port (1..65535)
      payload: {'type': 'random'|'pattern'|'file', 'pattern'?: str, 'length'?: int}
      For icmp: icmp_type (0..255), icmp_code (0..255), length (0..1500)
    """
    errors = []
    get = lambda k, d=None: spec.get(k, d)

    # Required basics
    _ok(bool(get("stream_name")), "stream_name", "Stream name is required.", errors)

    # L3
    _ok(bool(get("src_ip")) and _IP_RE.match(get("src_ip","")), "src_ip", "Valid IPv4 required.", errors)
    _ok(bool(get("dst_ip")) and _IP_RE.match(get("dst_ip","")), "dst_ip", "Valid IPv4 required.", errors)

    protocol = (get("protocol") or "").lower()
    _ok(protocol in {"tcp","udp","icmp"}, "protocol", "Protocol must be tcp, udp, or icmp.", errors)

    # Stream params
    try:
        pps = int(get("pps", 1000))
        _ok(1 <= pps <= 10_000_000, "pps", "pps must be 1..10,000,000.", errors)
    except Exception:
        errors.append({"field":"pps","message":"pps must be integer."})

    try:
        duration = int(get("duration", 10))
        _ok(0 <= duration <= 3600, "duration", "duration must be 0..3600 seconds.", errors)
    except Exception:
        errors.append({"field":"duration","message":"duration must be integer."})

    # L4 specifics
    if protocol in {"tcp","udp"}:
        for fld in ("src_port","dst_port"):
            v = get(fld)
            _ok(v is not None, fld, f"{fld} is required for {protocol}.", errors)
            try:
                if v is not None:
                    iv = int(v)
                    _ok(1 <= iv <= 65535, fld, f"{fld} must be 1..65535.", errors)
            except Exception:
                errors.append({"field": fld, "message": f"{fld} must be integer."})

        payload = get("payload", {"type":"random"})
        ptype = (payload.get("type") or "random").lower()
        _ok(ptype in {"random","pattern","file"}, "payload.type", "payload.type must be random|pattern|file.", errors)
        if ptype == "pattern":
            pat = payload.get("pattern", "")
            _ok(1 <= len(pat) <= 128, "payload.pattern", "Pattern must be 1..128 chars.", errors)
        if ptype == "random":
            # optional length
            length = payload.get("length", 64)
            try:
                il = int(length)
                _ok(0 <= il <= 1500, "payload.length", "Length must be 0..1500 bytes.", errors)
            except Exception:
                errors.append({"field":"payload.length","message":"Length must be integer."})

    elif protocol == "icmp":
        for fld, lo, hi in (("icmp_type",0,255),("icmp_code",0,255),("length",0,1500)):
            v = get(fld, 8 if fld=="icmp_type" else 0)
            try:
                iv = int(v)
                _ok(lo <= iv <= hi, fld, f"{fld} must be {lo}..{hi}.", errors)
            except Exception:
                errors.append({"field": fld, "message": f"{fld} must be integer."})

    return {"status": "success" if not errors else "failure", "errors": errors}

