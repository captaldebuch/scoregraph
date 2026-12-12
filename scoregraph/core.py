"""Convert MusicXML partwise scores to typed graphs, preserving their notation envelope."""
import argparse
from collections import defaultdict, deque
from fractions import Fraction
from hashlib import sha256
from pathlib import Path, PurePosixPath
import json
import os
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

VERSION = "scoregraph/0.2"
LIMIT = 16 * 1024 * 1024
EVENT_LIMIT = 40_000
OVERLAP_LIMIT = 120_000
DOCTYPE = re.compile(r'<!DOCTYPE\s+score-partwise\s+(?:PUBLIC\s+["\'][^"\']*["\']\s+["\'][^"\']*["\']|SYSTEM\s+["\'][^"\']*["\'])\s*>', re.I)
NOTE_STEPS = set("ABCDEFG")

class ScoreGraphError(ValueError):
    """Invalid or unsupported input."""

def _tag(e):
    return e.tag.rsplit("}", 1)[-1] if isinstance(e.tag, str) else ""

def _child(e, name):
    return next((x for x in e if _tag(x) == name), None)

def _val(e, name, default=None):
    child = _child(e, name)
    return child.text.strip() if child is not None and child.text else default

def _tree(xml):
    if len(xml.encode("utf-8")) > LIMIT:
        raise ScoreGraphError("XML exceeds the supported input size")
    # MusicXML standard external declarations need not be resolved. Deny
    # internal subsets and custom entities before parsing anything.
    stripped = DOCTYPE.sub("", xml)
    if re.search(r"<!DOCTYPE|<!ENTITY", stripped, re.I):
        raise ScoreGraphError("Unsupported DOCTYPE or entity declaration")
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True, insert_pis=True))
    return ET.fromstring(stripped, parser=parser)

def _utf8(blob):
    if len(blob) > LIMIT:
        raise ScoreGraphError("MusicXML exceeds 16 MiB")
    try:
        # Keep original characters, including the XML declaration and DOCTYPE.
        return blob.decode("utf-8")
    except UnicodeDecodeError as err:
        raise ScoreGraphError("Expected UTF-8 encoded MusicXML") from err

def load_musicxml(path):
    path = Path(path)
    if path.suffix.lower() != ".mxl":
        with path.open("rb") as f:
            return _utf8(f.read(LIMIT + 1))
    with zipfile.ZipFile(path) as z:
        def read(name):
            item = z.getinfo(name)
            if item.file_size > LIMIT:
                raise ScoreGraphError(f"MXL member too large: {name}")
            with z.open(item) as f:
                return _utf8(f.read(LIMIT + 1))
        container = _tree(read("META-INF/container.xml"))
        entries = [e for e in container.iter() if _tag(e) == "rootfile"]
        entry = next((e for e in entries if e.get("media-type") ==
                      "application/vnd.recordare.musicxml+xml"), entries[0] if entries else None)
        if entry is None:
            raise ScoreGraphError("MXL container has no rootfile")
        raw = entry.get("full-path", "")
        p = PurePosixPath(raw)
        if not raw or p.is_absolute() or ".." in p.parts or "\\" in raw:
            raise ScoreGraphError("Invalid MXL rootfile path")
        return read(raw)

def _q(n):
    f = Fraction(n)
    return str(f)

def _positive_int(value, field):
    try:
        n = int(value)
    except (ValueError, TypeError) as err:
        raise ScoreGraphError(f"Expected integer {field}") from err
    if n < 1:
        raise ScoreGraphError(f"Expected positive {field}")
    return n

def _parse_time(time):
    beat_e = [e for e in time if _tag(e) == "beats"]
    unit_e = [e for e in time if _tag(e) == "beat-type"]
    if not beat_e or len(beat_e) != len(unit_e):
        raise ScoreGraphError("Unsupported time signature (expected beats and beat-type)")
    out = []
    for beats, unit in zip(beat_e, unit_e):
        unit = _positive_int(unit.text, "beat-type")
        terms = [_positive_int(x, "beats") for x in (beats.text or "").split("+")]
        if len(terms) > 1:
            out.extend(Fraction(4 * a, unit) for a in terms)
        else:
            count = terms[0]
            grouping = 3 if unit >= 8 and count > 3 and count % 3 == 0 else 1
            if count > 256:
                raise ScoreGraphError("Time signature exceeds 256 subdivisions")
            out.extend([Fraction(4 * grouping, unit)] * (count // grouping))
    if len(out) > 256:
        raise ScoreGraphError("Time signature exceeds 256 beat groups")
    return out

def _pitch(note):
    p = _child(note, "pitch")
    if p is None:
        return None
    step, octave = _val(p, "step"), int(_val(p, "octave"))
    if step not in NOTE_STEPS or not 0 <= octave <= 9:
        raise ScoreGraphError("Unsupported pitch in MusicXML")
    return {"step": step, "alter": _q(_val(p, "alter", "0")), "octave": octave}

def _pitch_key(p):
    return (p["step"], p["alter"], p["octave"])

def _tie_marks(note):
    values = {e.get("type") for e in note if _tag(e) == "tie"}
    notations = _child(note, "notations")
    if notations is not None:
        values.update(e.get("type") for e in notations if _tag(e) == "tied"
                      and e.get("type") in ("start", "stop", "continue"))
    if "continue" in values:
        values.update(("stop", "start"))
    return sorted(values.intersection(("start", "stop")))

def _align_measures(nodes, edges, events, measures):
    """Align ordered, equally labelled part measures; never guess missing bars."""
    by_part = defaultdict(list)
    for node in nodes:
        if node["type"] == "measure":
            by_part[node["part"]].append(node)
    sequences = list(by_part.values())
    labels = [m["number"] for m in sequences[0]]
    if any([m["number"] for m in seq] != labels for seq in sequences[1:]):
        raise ScoreGraphError("Part measure counts or labels differ; align the edition first")
    nodes[:] = [n for n in nodes if n["type"] != "beat"]
    edges[:] = [e for e in edges if e["type"] not in ("contains_beat", "starts_on_beat")]
    warnings = []
    absolute = Fraction(0)
    event_by_measure = defaultdict(list)
    for _, _, ev in events:
        event_by_measure[ev["measure"]].append(ev)
    for column in zip(*sequences):
        meters = {tuple(measures[m["id"]]["groups"] or []) for m in column}
        meters.discard(())
        if len(meters) > 1:
            raise ScoreGraphError("Different part meters are unsupported; align the edition first")
        length = max(Fraction(m["length_q"]) for m in column)
        if length <= 0:
            raise ScoreGraphError("Cannot infer the duration of an empty measure")
        for m in column:
            info = measures[m["id"]]
            source_length = m["length_q"]
            if Fraction(source_length) != length:
                warnings.append({"code": "measure_extended_for_alignment", "measure": m["id"],
                                 "source_length_q": source_length, "length_q": _q(length)})
            if info["extent"] < Fraction(source_length) and not m["implicit"]:
                warnings.append({"code": "underfull_measure_padded", "measure": m["id"]})
            m.update(onset_q=_q(absolute), length_q=_q(length),
                     source_length_q=source_length, extent_q=_q(info["extent"]),
                     nominal_length_q=_q(sum(info["groups"])) if info["groups"] else None)
            spans = []
            start = Fraction(0)
            for index, group in enumerate(info["groups"] or []):
                if start >= length:
                    break
                stop = min(start + group, length)
                bid = f"{m['id']}:b{index}"
                nodes.append({"id": bid, "type": "beat", "measure": m["id"],
                              "index": index, "offset_q": _q(start), "length_q": _q(stop-start)})
                edges.append({"type": "contains_beat", "source": m["id"], "target": bid})
                spans.append((start, stop, bid))
                start = stop
            for ev in event_by_measure[m["id"]]:
                offset = Fraction(ev["offset_q"])
                ev["onset_q"] = _q(absolute + offset)
                for start, stop, bid in spans:
                    if start <= offset < stop:
                        edges.append({"type": "starts_on_beat", "source": ev["id"], "target": bid})
                        break
        absolute += length
    events[:] = [(Fraction(ev["onset_q"]), dur, ev) for _, dur, ev in events]
    return warnings


def _voice_relations(events, edges):
    """Chronological voice continuity and only temporally contiguous ties."""
    voices = defaultdict(list)
    for start, duration, ev in events:
        voices[ev["voice"]].append((start, duration, ev))
    for voice_events in voices.values():
        previous = None
        finish = Fraction(0)
        ties = defaultdict(deque)
        for start, duration, ev in sorted(voice_events, key=lambda x: x[0]):
            eid = ev["id"]
            if not ev["chord"]:
                if duration and start < finish:
                    raise ScoreGraphError("Overlapping principal events in one voice; use distinct voice labels")
                if previous is not None:
                    edges.append({"type": "next_in_voice", "source": previous, "target": eid})
                previous = eid
            finish = max(finish, start + duration)
            if ev["pitch"] and not ev["grace"]:
                key = _pitch_key(ev["pitch"])
                ties[key] = deque((end, source) for end, source in ties[key] if end >= start)
                if "stop" in ev["ties"]:
                    match = next(((end, source) for end, source in ties[key] if end == start), None)
                    if match:
                        ties[key].remove(match)
                        edges.append({"type": "tie", "source": match[1], "target": eid})
                if "start" in ev["ties"]:
                    ties[key].append((start + duration, eid))


def _project(xml, overlap=True, legacy=False):
    """Internal shared extraction; includes a lookup of event IDs to XML elements."""
    root = _tree(xml)
    if _tag(root) != "score-partwise":
        raise ScoreGraphError("Only MusicXML score-partwise is supported")
    nodes, edges, backing = [], [], {}
    events = []
    measure_info = {}
    previous_by_voice = {}
    open_ties = defaultdict(deque)

    def edge(kind, src, dst):
        edges.append({"type": kind, "source": src, "target": dst})

    parts = [e for e in root if _tag(e) == "part"]
    if not parts:
        raise ScoreGraphError("No score parts found")
    for pi, part in enumerate(parts):
        pid = f"p{pi}"
        nodes.append({"id": pid, "type": "part", "musicxml_id": part.get("id")})
        div, groups, absolute = 1, None, Fraction(0)
        seen_voices = set()
        part_measures = [x for x in part if _tag(x) == "measure"]
        if not part_measures:
            raise ScoreGraphError("Part has no measures")
        for mi, measure in enumerate(part_measures):
            if not legacy and measure.get("non-controlling") == "yes":
                raise ScoreGraphError("Non-controlling measures are unsupported")
            if mi >= EVENT_LIMIT or len(nodes) > 160_000:
                raise ScoreGraphError("Measure count exceeds supported limit")
            mid = f"{pid}:m{mi}"
            cursor = Fraction(0)
            end = Fraction(0)
            chord_from = None
            note_index = 0
            placements = []
            for item in measure:
                kind = _tag(item)
                if kind == "attributes":
                    d = _val(item, "divisions")
                    if d is not None:
                        div = _positive_int(d, "divisions")
                    time = _child(item, "time")
                    if time is not None:
                        if cursor or (placements and not legacy):
                            raise ScoreGraphError("Mid-measure meter changes are not supported")
                        extra_times = [x for x in item if _tag(x) == "time"]
                        if len(extra_times) != 1:
                            raise ScoreGraphError("Simultaneous staff-specific meters are not supported")
                        groups = _parse_time(time)
                elif kind in ("forward", "backup"):
                    delta = Fraction(_positive_int(_val(item, "duration"), "duration"), div)
                    cursor += delta if kind == "forward" else -delta
                    if cursor < 0:
                        raise ScoreGraphError("Backup precedes measure start")
                    end = max(end, cursor)
                    chord_from = None
                elif kind == "note":
                    if len(events) + len(placements) >= EVENT_LIMIT:
                        raise ScoreGraphError("Event limit exceeded (40000)")
                    grace = _child(item, "grace") is not None
                    if not grace and _child(item, "duration") is None:
                        raise ScoreGraphError("Non-grace note without duration")
                    duration = Fraction(0) if grace else Fraction(
                        _positive_int(_val(item, "duration"), "duration"), div)
                    chord = _child(item, "chord") is not None
                    if chord and chord_from is None:
                        raise ScoreGraphError("Chord member without preceding note")
                    voice = _val(item, "voice", "1")
                    staff = _val(item, "staff", "1")
                    if chord and ((voice, staff, grace) != chord_from[1:] if legacy
                                  else (voice, grace) != (chord_from[1], chord_from[3])):
                        raise ScoreGraphError("Cross-voice, cross-staff, or grace/regular chord")
                    offset = chord_from[0] if chord else cursor
                    if not chord:
                        chord_from = (offset, voice, staff, grace)
                        cursor += duration
                    end = max(end, offset + duration)
                    eid = f"{mid}:e{note_index}"
                    note_index += 1
                    pitch = _pitch(item)
                    is_rest = _child(item, "rest") is not None
                    if not is_rest and pitch is None:
                        raise ScoreGraphError("Unpitched note is unsupported")
                    voice_key = voice.replace('%', '%25').replace(':', '%3A')
                    vid = (f"{pid}:v:{staff.replace('%', '%25').replace(':', '%3A')}:{voice_key}"
                           if legacy else f"{pid}:v:{voice_key}")
                    if vid not in seen_voices:
                        seen_voices.add(vid)
                        nodes.append({"id": vid, "type": "voice", "part": pid,
                                      "staff": staff, "voice": voice})
                        if not legacy:
                            del nodes[-1]["staff"]
                        edge("contains_voice", pid, vid)
                    event = {"id": eid, "type": "rest" if is_rest else "note",
                             "part": pid, "measure": mid, "voice": vid,
                             "offset_q": _q(offset), "onset_q": _q(absolute + offset),
                             "duration_q": _q(duration), "chord": chord, "grace": grace,
                             "pitch": pitch, "ties": _tie_marks(item)}
                    if not legacy:
                        event["staff"] = staff
                    placements.append((offset, duration, event, item))
            nominal = sum(groups, Fraction(0)) if groups else None
            explicit = measure.get("implicit") == "yes"
            short_first = mi == 0 and nominal is not None and 0 < end < nominal
            length = end if explicit or short_first or nominal is None else max(end, nominal)
            # A final short bar commonly complements the initial pickup.
            if not legacy and mi == len(part_measures)-1 and nominal and 0 < end < nominal:
                length = end
            measure_info[mid] = {"extent": end, "groups": groups}
            nodes.append({"id": mid, "type": "measure", "part": pid,
                          "number": measure.get("number"),
                          "onset_q": _q(absolute), "length_q": _q(length),
                          "implicit": explicit, "short_first_measure": short_first,
                          "new_page": any(_tag(x) == "print" and x.get("new-page") == "yes"
                                          for x in measure)})
            edge("contains_measure", pid, mid)
            # Metrical beat groups are clipped to sounding measure length. No
            # inferred upbeat index; the excerpt begins at its local time zero.
            beat_spans = []
            start = Fraction(0)
            for gi, group in enumerate(groups or []):
                if start >= length:
                    break
                stop = min(start + group, length)
                bid = f"{mid}:b{gi}"
                nodes.append({"id": bid, "type": "beat", "measure": mid,
                              "index": gi, "offset_q": _q(start), "length_q": _q(stop-start)})
                edge("contains_beat", mid, bid)
                beat_spans.append((start, stop, bid))
                start = stop
            for offset, duration, ev, item in placements:
                eid = ev["id"]
                nodes.append(ev)
                backing[eid] = item
                events.append((absolute+offset, duration, ev))
                edge("contains_event", mid, eid)
                edge("has_event", ev["voice"], eid)
                for start, stop, bid in beat_spans:
                    if start <= offset < stop:
                        edge("starts_on_beat", eid, bid)
                        break
                pred = previous_by_voice.get(ev["voice"])
                # MusicXML serial order within a voice, grouping chord members.
                if legacy and pred and not ev["chord"]:
                    edge("next_in_voice", pred, eid)
                if not ev["chord"]:
                    previous_by_voice[ev["voice"]] = eid
                if legacy and ev["pitch"] and not ev["grace"] and ev["ties"]:
                    key = (ev["voice"], _pitch_key(ev["pitch"]))
                    if "stop" in ev["ties"] and open_ties[key]:
                        edge("tie", open_ties[key].popleft(), eid)
                    if "start" in ev["ties"]:
                        open_ties[key].append(eid)
            absolute += length

    warnings = []
    if not legacy:
        warnings = _align_measures(nodes, edges, events, measure_info)
        _voice_relations(events, edges)
    groups = defaultdict(list)
    for start, dur, ev in events:
        groups[start].append((dur, ev))
    active = []
    overlaps = 0
    for start, group in sorted(groups.items()):
        sounding = [(d, e) for d, e in group if e["type"] == "note" and d > 0]
        if sounding:
            oid = "onset:" + _q(start)
            nodes.append({"id": oid, "type": "onset", "onset_q": _q(start)})
            for _, ev in sounding:
                edge("at_onset", ev["id"], oid)
        if overlap:
            active = [(finish, event) for finish, event in active if finish > start]
            for dur, ev in sounding:
                for _, other in active:
                    if ev["voice"] == other["voice"]:
                        continue
                    overlaps += 1
                    if overlaps > OVERLAP_LIMIT:
                        raise ScoreGraphError("Overlap edge limit exceeded; use --no-overlap")
                    edge("overlaps", other["id"], ev["id"])
            active.extend((start + dur, ev) for dur, ev in sounding)
    payload = {"schema": "scoregraph/0.1" if legacy else VERSION,
               "time_unit": "quarter_note", "include_overlap": overlap,
               "nodes": nodes, "edges": edges}
    if not legacy:
        payload["warnings"] = warnings
    return payload, root, backing

def to_graph(xml, overlap=True):
    """Graph plus a structural MusicXML source envelope."""
    if not isinstance(xml, str) or type(overlap) is not bool:
        raise ScoreGraphError("Expected XML text and a boolean overlap option")
    payload, _, _ = _project(xml, overlap)
    payload["envelope"] = {"encoding": "utf-8", "xml": xml,
                           "sha256": sha256(xml.encode("utf-8")).hexdigest()}
    return payload

def _canonical_pitch(p):
    try:
        if set(p) != {"step", "alter", "octave"} or p["step"] not in NOTE_STEPS:
            raise ValueError()
        o = p["octave"]
        if type(o) is not int or not 0 <= o <= 9:
            raise ValueError()
        alter = Fraction(p["alter"])
        if not -4 <= alter <= 4 or 100%alter.denominator:
            raise ValueError()
        return p["step"], alter, o
    except (ValueError, TypeError, KeyError, ZeroDivisionError) as err:
        raise ScoreGraphError("Pitch edits require A–G, octave 0–9, and a decimal alter in [-4,4]") from err

def from_graph(payload):
    """Reconstruct original XML or apply validated pitch edits. Reject other edits."""
    if not isinstance(payload, dict) or payload.get("schema") not in (VERSION, "scoregraph/0.1"):
        raise ScoreGraphError("Unsupported graph schema")
    env = payload.get("envelope")
    if not isinstance(env, dict) or not isinstance(env.get("xml"), str) or env.get("encoding") != "utf-8":
        raise ScoreGraphError("Missing or invalid MusicXML envelope")
    xml = env["xml"]
    if sha256(xml.encode("utf-8")).hexdigest() != env.get("sha256"):
        raise ScoreGraphError("MusicXML envelope hash mismatch")
    if type(payload.get("include_overlap")) is not bool:
        raise ScoreGraphError("Invalid overlap option")
    legacy = payload["schema"] == "scoregraph/0.1"
    reference, root, backing = _project(xml, payload["include_overlap"], legacy=legacy)
    if set(payload) != set(reference) | {"envelope"} or payload.get("warnings") != reference.get("warnings"):
        raise ScoreGraphError("Only pitch edits are supported; graph metadata changed")
    if payload.get("time_unit") != "quarter_note" or payload.get("edges") != reference["edges"]:
        raise ScoreGraphError("Only pitch edits are supported; graph edges changed")
    read_nodes = payload.get("nodes")
    if not isinstance(read_nodes, list) or len(read_nodes) != len(reference["nodes"]):
        raise ScoreGraphError("Only pitch edits are supported; node count changed")
    edits = {}
    for orig, edited in zip(reference["nodes"], read_nodes):
        if not isinstance(edited, dict):
            raise ScoreGraphError("Invalid graph node")
        if orig == edited:
            continue
        if orig["type"] != "note" or any(orig.get(k) != edited.get(k) for k in set(orig)|set(edited)
                                         if k != "pitch") or set(orig) != set(edited):
            raise ScoreGraphError("Only pitch edits are supported; other node fields changed")
        edits[orig["id"]] = _canonical_pitch(edited["pitch"])
    if not edits:
        return xml
    by_id = {n["id"]: n for n in reference["nodes"]}
    tie_members = set()
    for ed in reference["edges"]:
        if ed["type"] != "tie":
            continue
        a, b = ed["source"], ed["target"]
        tie_members.update([a, b])
        if (a in edits or b in edits) and edits.get(a, _canonical_pitch(by_id[a]["pitch"])) != edits.get(b, _canonical_pitch(by_id[b]["pitch"])):
            raise ScoreGraphError("Pitch edit would split a tie; edit all tied segments together")
    for eid, (step, alter, octave) in edits.items():
        note = backing[eid]
        linked_marks = set()
        for ed in reference["edges"]:
            if ed["type"] == "tie":
                if ed["source"] == eid:
                    linked_marks.add("start")
                if ed["target"] == eid:
                    linked_marks.add("stop")
        if set(by_id[eid]["ties"]) - linked_marks:
            raise ScoreGraphError("Cannot safely edit a dangling tie")
        pitch = _child(note, "pitch")
        _child(pitch, "step").text = step
        _child(pitch, "octave").text = str(octave)
        el = _child(pitch, "alter")
        if not alter:
            if el is not None:
                pitch.remove(el)
        else:
            if el is None:
                namespace = pitch.tag.rsplit("}", 1)[0] + "}" if "}" in pitch.tag else ""
                el = ET.Element(namespace + "alter")
                pitch.insert(1, el)
            el.text = format(float(alter), ".2f").rstrip("0").rstrip(".")
        accidental = _child(note, "accidental")
        if accidental is not None:
            note.remove(accidental)
    result = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    checked, _, _ = _project(result, payload["include_overlap"], legacy=legacy)
    if checked["edges"] != reference["edges"]:
        raise ScoreGraphError("Pitch edits change inferred graph relations")
    return result

def _write_output(path, data, force=False):
    """Publish complete bytes only; default refuses existing files, including links."""
    path = Path(path)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.scoregraph-', delete=False) as f:
            temp = Path(f.name)
            f.write(data)
        if force:
            os.replace(temp, path)
        else:
            os.link(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main(argv=None):
    cli = argparse.ArgumentParser(prog="scoregraph", description=__doc__)
    sub = cli.add_subparsers(dest="command", required=True)
    to = sub.add_parser("to-graph")
    to.add_argument("input", help="MusicXML (.musicxml, .xml or compressed .mxl)")
    to.add_argument("output", help="JSON file")
    to.add_argument("--no-overlap", action="store_true", help="omit overlapping-note edges")
    back = sub.add_parser("to-score")
    back.add_argument("input", help="graph JSON with source envelope")
    back.add_argument("output", help="MusicXML file (uncompressed)")
    for parser in (to, back):
        parser.add_argument("--force", action="store_true", help="replace an existing output file")
    a = cli.parse_args(argv)
    try:
        if (Path(a.input).resolve() == Path(a.output).resolve() or
            (Path(a.output).exists() and os.path.samefile(a.input, a.output))):
            raise ScoreGraphError("Input and output paths must differ")
        if a.command == "to-graph":
            payload = to_graph(load_musicxml(a.input), not a.no_overlap)
            _write_output(a.output, (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), a.force)
        else:
            p = Path(a.input)
            if p.stat().st_size > 128*1024*1024:
                raise ScoreGraphError("JSON exceeds 128 MiB")
            xml = from_graph(json.loads(p.read_bytes()))
            _write_output(a.output, xml.encode("utf-8"), a.force)
    except (ScoreGraphError, OSError, ValueError, TypeError, KeyError, ET.ParseError,
            zipfile.BadZipFile, RuntimeError, ZeroDivisionError, OverflowError) as err:
        cli.exit(2, f"scoregraph: {err}\n")
    return 0
