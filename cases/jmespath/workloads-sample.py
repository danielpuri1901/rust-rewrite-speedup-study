"""Public sample of the timing workloads, copied from the referee. Timed runs use fresh seeds.

Run it with an environment that has your arm installed: python cases/jmespath/workloads-sample.py
It prints the time of one call per workload and size, with inputs from the seed "public".
"""
import jmespath

SIZES = {"S": 10, "M": 300, "L": 10000}
WALL_COUNTS = {"S": 2500, "M": 120, "L": 4}  # calls in the wall-clock check; about half a second for the original

NAMES = ["ann", "bob", "cy", "dee", "eve", "fay", "gus", "hal", "ida", "jo", "kai", "lu", "max", "ned", "ola", "pat"]
TAGS = ["red", "green", "blue", "admin", "dev", "ops", "new", "vip", "beta"]
CITIES = ["Oslo", "Lima", "Pune", "Kobe", "Graz", "Nice", "Cork", "Bonn"]
KEYS = ["foo", "bar", "baz", "name", "age", "tags", "items", "price", "id", "meta", "city", "score"]


def _person(rng, i):
    return {
        "id": i,
        "name": rng.choice(NAMES) + str(rng.randint(0, 999)),
        "age": rng.randint(1, 90),
        "score": round(rng.uniform(0, 100), 2),
        "active": rng.random() < 0.7,
        "tags": rng.sample(TAGS, rng.randint(0, 4)),
        "address": {"city": rng.choice(CITIES), "zip": str(rng.randint(10000, 99999))},
    }


def make_search(rng, size):
    age = rng.randint(18, 70)
    tag = rng.choice(TAGS)
    city = rng.choice(CITIES)
    k = rng.randint(1, 5)
    expressions = [
        "people[?age > `%d`].name" % age,
        "people[?contains(tags, '%s') && active].{n: name, c: address.city}" % tag,
        "sort_by(people, &score)[-%d:].name" % k,
        "max_by(people[?age < `%d`], &age).name" % (age + 10),
        "length(people[?address.city == '%s'])" % city,
        "people[*].address.city | sort(@)[:%d]" % k,
        "sum(people[?age >= `%d`].score)" % age,
        "people[?age < `%d`] | [*].{name: name, first: tags[0]} | [?first != null] | length(@)" % age,
    ]
    return {"expressions": expressions, "doc": {"people": [_person(rng, i) for i in range(size)], "meta": {"count": size}}}


def run_search(data):
    jmespath.parser.Parser.purge()  # the cache would otherwise hide parsing on repeated inputs
    doc = data["doc"]
    return [jmespath.search(expression, doc) for expression in data["expressions"]]


def _expression(rng, n):
    a, b, c, d = (rng.choice(KEYS) for _ in range(4))
    shapes = [
        "%s.%s[?%s > `%d`].%s" % (a, b, c, n, d),
        "sort_by(%s, &%s)[%d:%d].%s" % (a, b, n % 7, n % 7 + 3, c),
        "{%s: %s, %s: %s[%d], n%d: length(%s)}" % (a, b, c, d, n % 5, n, a),
        "%s[*].%s | [?@ != 'x%d'] | [0]" % (a, b, n),
        "%s || %s && !%s.%s || `%d`" % (a, b, c, d, n),
        "%s[%d].%s.%s[*].%s" % (a, n % 9, b, c, d),
        "max_by(%s, &%s).%s || '%d'" % (a, b, c, n),
        "%s[?%s == '%s%d' || %s < `%d`].[%s, %s]" % (a, b, c, n, d, n, a, b),
        "%s.*.%s[] | sort(@) | [-%d:]" % (a, b, n % 4 + 1),
        "j%d.%s.%s.%s.%s.%s.%s.%s" % (n, a, b, c, d, a, b, c),
    ]
    return shapes[n % len(shapes)]


def make_compile(rng, size):
    base = rng.randint(0, 10 ** 6)
    return [_expression(rng, base + i) for i in range(size)]


def run_compile(expressions):
    jmespath.parser.Parser.purge()  # every expression is parsed, none comes from an earlier call
    compiled = [jmespath.compile(expression) for expression in expressions]
    return (len(compiled), repr(compiled[0]), repr(compiled[-1]))


REUSE = "{id: id, name: name, adult: age >= `18`, top: sort_by(items, &price)[-1].name, total: sum(items[*].price), tags: join(',', sort(tags)), city: address.city}"


def make_docs(rng, size):
    docs = []
    for i in range(size):
        doc = _person(rng, i)
        doc["items"] = [{"name": rng.choice(TAGS), "price": rng.randint(1, 500) / 4} for _ in range(rng.randint(0, 5))]
        docs.append(doc)
    return docs


def run_reuse(docs):
    compiled = jmespath.compile(REUSE)
    return [compiled.search(doc) for doc in docs]


WORKLOADS = {
    "search_people": (make_search, run_search),
    "compile_many": (make_compile, run_compile),
    "reuse_compiled": (make_docs, run_reuse),
}

if __name__ == "__main__":
    import random
    import time

    for name, (make, run) in WORKLOADS.items():
        for size_name, size in SIZES.items():
            data = make(random.Random(f"public:{name}-{size_name}"), size)
            run(data)
            times = []
            for _ in range(5):
                start = time.perf_counter()
                run(data)
                times.append(time.perf_counter() - start)
            print(f"{name}-{size_name}: {min(times) * 1e3:.3f} ms")
