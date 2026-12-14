"""Deterministic bounded two-column relationship diagram; tables remain authoritative."""


def diagram(relationships, product_keys):
    # Distinct lanes intentionally show a repository twice if it acts in both roles.
    # Never omit edges silently; use the complete evidence table for larger graphs.
    consumers = {e["consumer_key"]: e["consumer"] for e in relationships}
    suppliers = {e["supplier_key"]: e["supplier"] for e in relationships}
    if not relationships or len(consumers)>20 or len(suppliers)>20 or len(relationships)>80:
        return {"available":False, "too_large":bool(relationships)}
    def lane(items, x):
        return [{"key":key, "name":name, "external":key not in product_keys,
                 "x":x, "y":44+i*38} for i,(key,name) in enumerate(sorted(items.items(), key=lambda item:(item[1],item[0])))]
    left,right=lane(consumers,12),lane(suppliers,568)
    a,b={n["key"]:n for n in left},{n["key"]:n for n in right}
    links=[]
    for edge in relationships:
        y1,y2=a[edge["consumer_key"]]["y"]+14,b[edge["supplier_key"]]["y"]+14
        links.append({"path":f"M 272 {y1} C 385 {y1}, 455 {y2}, 568 {y2}",
                      "weak":edge["confidence"] in ("inferred","stale or unavailable"),
                      "deployment":edge["kind"]=="deployment",
                      "title":f'{edge["consumer"]} → {edge["supplier"]}: {edge["kind"]} ({edge["confidence"]})'})
    return {"available":True,"too_large":False,"nodes":left+right,"links":links,
            "height":52+38*max(len(left),len(right))}
