# =============================================================================
# utils/ons_services.py
# Finding an ONS Open Geography feature service when the configured name does not answer. ArcGIS replies HTTP 400 to a service name that does not exist, so a
# wrong name says nothing about the right one. The service directory lists every name; this picks the ones that match and ranks them.
# =============================================================================

import json
import re
import urllib.error
import urllib.request

# Lower is better: generalised first (smallest, and what the constituency job uses), then clipped, then full extent, then ultra generalised.
_LOOKUP_SUFFIXES = ("_NC", "_LU", "_LOOKUP", "_NAMES_AND_CODES")
_RESOLUTION_RANK = {"BGC": 0, "BFC": 1, "BFE": 2, "BSC": 3, "BUC": 4}


def rank_services(listing, keywords, year="2024"):
    """
    Feature service names from an ArcGIS directory listing (the JSON of .../rest/services?f=json) that contain every keyword of at least one group, case-insensitively (ONS also uses short names such as LRF_DEC_2024_EW_BGC).
    Best first: the year's names before others, then BGC, BFC, BFE, BSC, BUC, then alphabetical. Only FeatureServer entries are kept.
    """
    groups = [keywords] if keywords and isinstance(keywords[0], str) else keywords   # one group of words, or several alternatives
    groups = [[k.lower() for k in g] for g in groups]
    out = []
    for s in (listing or {}).get("services", []):
        name, kind = str(s.get("name", "")), str(s.get("type", ""))
        if kind != "FeatureServer":
            continue
        if name.upper().endswith(_LOOKUP_SUFFIXES):   # names-and-codes and lookup tables carry no boundaries
            continue
        low = name.lower()
        if not any(all(k in low for k in g) for g in groups):
            continue
        res = next((r for r in _RESOLUTION_RANK if name.upper().endswith("_" + r) or f"_{r}_" in name.upper()), None)
        out.append((0 if year in name else 1, _RESOLUTION_RANK.get(res, 9), name))
    return [n for _, _, n in sorted(out)]


def fetch_listing(base, timeout=60):
    """The service directory as a dict, or None with the reason printed."""
    url = base.rstrip("/") + "/?f=json"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        print(f"Could not read the service directory {url}\n  {type(e).__name__}: {str(e)[:200]}")
        return None


def pick_layer_id(meta, wanted=0):
    """
    The layer id to query from a FeatureServer's own description (the JSON of .../FeatureServer?f=json). The wanted id is kept when the service has it; otherwise the first
    polygon layer, then the first layer. None when the service lists no layers. ONS numbers a layer 0 in some services and not in others.
    """
    layers = [l for l in (meta or {}).get("layers", []) if isinstance(l, dict) and "id" in l]
    if not layers:
        return None
    if any(l["id"] == wanted for l in layers):
        return wanted
    poly = [l for l in layers if "polygon" in str(l.get("geometryType", "")).lower()]
    return (poly or layers)[0]["id"]


def with_real_layer(url, timeout=60):
    """`url` with its /FeatureServer/<n>/query layer id replaced by the one the service really has. Unchanged when the service cannot be described."""
    m = re.match(r"^(.*?/FeatureServer)/(\d+)(/query.*)$", url)
    if not m:
        return url
    root, wanted, rest = m.group(1), int(m.group(2)), m.group(3)
    try:
        with urllib.request.urlopen(root + "?f=json", timeout=timeout) as r:
            lid = pick_layer_id(json.loads(r.read().decode("utf-8")), wanted)
    except Exception:
        return url
    return url if lid is None else f"{root}/{lid}{rest}"


def server_reply(url, timeout=60, limit=400):
    """What the server actually says to this URL, for a failure that read_file reports only as 'HTTP Error 400'. Never raises."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return f"{r.status} {r.read(limit).decode('utf-8', 'replace')}"
    except urllib.error.HTTPError as e:
        return f"{e.code} {e.read(limit).decode('utf-8', 'replace')}"
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:limit]}"


def has_geometry(frame):
    """True when the frame has a geometry column with at least one shape. A names-and-codes table comes back with the column but nothing in it."""
    try:
        return bool(frame.geometry.notna().any() and not frame.geometry.is_empty.all())
    except Exception:
        return False


def read_first_service(urls, read_file, base, keywords, query):
    """
    Read the first URL in `urls` that answers with features that carry geometry. If none does, list the directory at `base`, print the names that match `keywords`, and try each in rank
    order with `query` appended. Returns (frame, url_used). Raises with the names found, so the right one can be put in config.py.
    """
    last = None
    for url in urls:
        try:
            url = with_real_layer(url)
            g = read_file(url)
            if len(g) > 0 and has_geometry(g):
                return g, url
            last = "no features" if len(g) == 0 else "no geometry"
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:200]}"
            print(f"Could not read {url}\n  {last}\n  Server says: {server_reply(url)}")
    print("None of the configured services answered. Asking the service directory for names that match.")
    names = rank_services(fetch_listing(base), keywords)
    print(f"Matching feature services ({len(names)}): {names}")
    for name in names:
        url = base.rstrip("/") + "/" + name + query
        if url in urls:   # already tried above
            continue
        try:
            url = with_real_layer(url)
            g = read_file(url)
            if len(g) > 0 and has_geometry(g):
                print(f"Used {name}. Put it in config.py so the job does not need to search.")
                return g, url
        except Exception as e:
            print(f"Could not read {url}\n  {type(e).__name__}: {str(e)[:200]}\n  Server says: {server_reply(url)}")
    raise Exception(f"No ONS service answered ({last}). Matching names in the directory: {names}. Put the right one in config.py.")
