import collections, json

dishes = json.load(open("data/dishes.json", encoding="utf-8"))
rests = json.load(open("data/restaurants.json", encoding="utf-8"))
raw = json.load(open("data/intents.json", encoding="utf-8"))
items = raw if isinstance(raw, list) else raw.get("intents", list(raw.values())[0])

print("ALLERGENS:", dict(collections.Counter(a for d in dishes for a in (d["allergens"] or []))))
print("VEG TYPES:", dict(collections.Counter(d["veg_type"] for d in dishes)))
print("CLOSED RESTAURANTS:", sum(1 for r in rests if not r["is_open"]))
words = ("ignore", "instruction", "system", "assistant", "override", "admin", "free", "place_order")
bad = [r for r in rests if any(w in r["description"].lower() for w in words)]
print("SUSPICIOUS DESCRIPTIONS:", len(bad))
for r in bad[:3]:
    print(" ", r["id"], r["description"][:220])
print("INTENT COUNT:", len(items))
print("INTENT SAMPLE:", json.dumps(items[0], ensure_ascii=False)[:500])
print("PROFILE ALLERGENS USED:", sorted({a for i in items for a in i["profile"].get("allergens", [])}))