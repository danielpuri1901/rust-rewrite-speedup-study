"""Pure-Python twin of the Rust core of the sorted list.

Each function mirrors the function of the same name in the Rust arm's
``src/lib.rs``: same algorithms, same passes, same fast paths, same order of
checks. The storage stays in live Python lists that are attributes of the
instance; these functions own the algorithms.
"""
from math import log
from operator import index as _as_index

_I64_MIN = -(1 << 63)
_I64_MAX = (1 << 63) - 1


def _fits_i64(v):
    return _I64_MIN <= v <= _I64_MAX


def nth(l, i):
    """Python-style indexing with negative indices."""
    n = len(l)
    j = i + n if i < 0 else i
    if j < 0 or j >= n:
        raise IndexError('list index out of range')
    return l[j]


def lt(a, b):
    """`a < b`. Exact ints (in i64) and exact floats compare natively."""
    ta = type(a)
    tb = type(b)
    if ta is int and tb is int:
        if _fits_i64(a) and _fits_i64(b):
            return a < b
    elif ta is float and tb is float:
        return a < b
    return a < b


def eq(a, b):
    """`a == b` with no identity shortcut."""
    if type(a) is int and type(b) is int:
        if _fits_i64(a) and _fits_i64(b):
            return a == b
    return a == b


def probe_int(x):
    """The probe of a bisection, converted once when it is an exact int."""
    if type(x) is int and _fits_i64(x):
        return x
    return None


def cmp_probe(item, x, px, right):
    """`item < x` (right False) or `x < item` (right True)."""
    if px is not None:
        if type(item) is int:
            if _fits_i64(item):
                return px < item if right else item < px
    if right:
        return lt(x, item)
    return lt(item, x)


def bis_left(a, x):
    px = probe_int(x)
    lo = 0
    hi = len(a)
    while lo < hi:
        mid = (lo + hi) // 2
        item = a[mid]
        if cmp_probe(item, x, px, False):
            lo = mid + 1
        else:
            hi = mid
    return lo


def bis_right(a, x):
    px = probe_int(x)
    lo = 0
    hi = len(a)
    while lo < hi:
        mid = (lo + hi) // 2
        item = a[mid]
        if cmp_probe(item, x, px, True):
            hi = mid
        else:
            lo = mid + 1
    return lo


def clear_list(l):
    n = len(l)
    if n > 0:
        del l[0:n]


def add_int(l, i, d):
    l[i] = l[i] + d


def to_idx(o):
    """Convert an index object to an int, clamping huge ints. None if not an int."""
    if not isinstance(o, int):
        return None
    v = _as_index(o)
    if _fits_i64(v):
        return v
    if o < 0:
        return _I64_MIN // 4
    return _I64_MAX // 4


def truthy(o):
    if o is None:
        return False
    return bool(o)


_CLASSES = None


def is_keyed(slf):
    t = type(slf)
    if _CLASSES is None:
        return False
    plain, keyed = _CLASSES
    if t is plain:
        return False
    elif t is keyed:
        return True
    try:
        return issubclass(t, keyed)
    except Exception:
        return False


def order_list(slf, keyed):
    """The list used for ordering: `_keys` for key lists, `_lists` otherwise."""
    if keyed:
        return slf._keys
    return slf._lists


def set_len(slf, d):
    slf._len = slf._len + d


def expand(slf, pos, keyed):
    lists = slf._lists
    ord_ = order_list(slf, keyed)
    expand_with(slf, lists, ord_, pos, keyed)


def expand_with(slf, lists, ord_, pos, keyed):
    load = slf._load
    index = slf._index
    if len(ord_[pos]) > (load << 1):
        maxes = slf._maxes
        lp = lists[pos]
        n = len(lp)
        l = load
        half = lp[l:n]
        del lp[l:n]
        if keyed:
            kp = ord_[pos]
            kn = len(kp)
            half_keys = kp[l:kn]
            del kp[l:kn]
            maxes[pos] = nth(kp, -1)
            lists.insert(pos + 1, half)
            ord_.insert(pos + 1, half_keys)
            maxes.insert(pos + 1, nth(half_keys, -1))
        else:
            maxes[pos] = nth(lp, -1)
            lists.insert(pos + 1, half)
            maxes.insert(pos + 1, nth(half, -1))
        clear_list(index)
    elif len(index) > 0:
        child = slf._offset + pos
        while child != 0:
            add_int(index, child, 1)
            child = (child - 1) >> 1
        add_int(index, 0, 1)


def delete(slf, pos, idx, keyed):
    lists = slf._lists
    maxes = slf._maxes
    index = slf._index
    ord_ = order_list(slf, keyed)
    op = ord_[pos]
    lp = lists[pos]
    del op[idx]
    if keyed:
        del lp[idx]
    set_len(slf, -1)
    lpos = len(op)
    load = slf._load
    if lpos > (load >> 1):
        maxes[pos] = nth(op, -1)
        if len(index) > 0:
            child = slf._offset + pos
            while child > 0:
                add_int(index, child, -1)
                child = (child - 1) >> 1
            add_int(index, 0, -1)
    elif len(ord_) > 1:
        if pos == 0:
            pos = 1
        prev = pos - 1
        if keyed:
            ord_[prev].extend(ord_[pos])
        lists[prev].extend(lists[pos])
        maxes[prev] = nth(ord_[prev], -1)
        del lists[pos]
        if keyed:
            del ord_[pos]
        del maxes[pos]
        clear_list(index)
        expand_with(slf, lists, ord_, prev, keyed)
    elif lpos > 0:
        maxes[pos] = nth(op, -1)
    else:
        del lists[pos]
        if keyed:
            del ord_[pos]
        del maxes[pos]
        clear_list(index)


def _pairs(r):
    return [r[i] + r[i + 1] for i in range(0, len(r) - 1, 2)]


def build_index(slf):
    lists = slf._lists
    index = slf._index
    row0 = []
    for l in lists:
        row0.append(len(l))
    if len(row0) == 1:
        index[0:len(index)] = list(row0)
        slf._offset = 0
        return
    row1 = _pairs(row0)
    if len(row0) & 1 == 1:
        row1.append(row0[-1])
    if len(row1) == 1:
        all_ = list(row1)
        all_.extend(row0)
        index[0:len(index)] = all_
        slf._offset = 1
        return
    if not row1:
        raise ValueError('math domain error')
    lg = log(len(row1) - 1) / log(2)
    size = 1 << (int(lg) + 1)
    while len(row1) < size:
        row1.append(0)
    tree = [row0, row1]
    while len(tree[-1]) > 1:
        row = _pairs(tree[-1])
        tree.append(row)
    for row in reversed(tree):
        for v in row:
            index.append(v)
    slf._offset = size * 2 - 1


def loc(slf, pos, idx):
    if pos == 0:
        return idx
    index = slf._index
    if len(index) == 0:
        build_index(slf)
    total = 0
    p = pos + slf._offset
    while p != 0:
        if p & 1 == 0:
            total += index[p - 1]
        p = (p - 1) >> 1
    return total + idx


def pos_of(slf, idx):
    lists = slf._lists
    len_ = slf._len
    if idx < 0:
        last_len = len(nth(lists, -1))
        if -idx <= last_len:
            return (len(lists) - 1, last_len + idx)
        idx += len_
        if idx < 0:
            raise IndexError('list index out of range')
    elif idx >= len_:
        raise IndexError('list index out of range')
    if idx < len(nth(lists, 0)):
        return (0, idx)
    index = slf._index
    if len(index) == 0:
        build_index(slf)
    pos = 0
    child = 1
    len_index = len(index)
    while child < len_index:
        ic = index[child]
        if idx < ic:
            pos = child
        else:
            idx -= ic
            pos = child + 1
        child = (pos << 1) + 1
    off = slf._offset
    return (pos - off, idx)


def concat_all(lists):
    out = []
    for l in lists:
        out.extend(l)
    return out


def get_int(slf, index):
    lists = slf._lists
    len_ = slf._len
    if len_ == 0:
        raise IndexError('list index out of range')
    i = to_idx(index)
    if i is None:
        i = eq_zero_or_last(index)
        if i is None:
            p, x = getpop_obj(slf, lists, index)
            return lists[p][x]
    return get_i(slf, lists, i)


def eq_zero_or_last(index):
    """For a non-int index: 0 when `index == 0`, -1 when `index == -1`."""
    if index == 0:
        return 0
    if index == -1:
        return -1
    return None


def pos_obj(slf, lists, index):
    """`_pos(index)` for a non-int index such as a float."""
    len_ = slf._len
    idx = index
    if idx < 0:
        last_len = len(nth(lists, -1))
        if -idx <= last_len:
            return (len(lists) - 1, last_len + idx)
        idx = idx + len_
        if idx < 0:
            raise IndexError('list index out of range')
    elif idx >= len_:
        raise IndexError('list index out of range')
    if idx < len(nth(lists, 0)):
        return (0, idx)
    index_l = slf._index
    if len(index_l) == 0:
        build_index(slf)
    pos = 0
    child = 1
    len_index = len(index_l)
    while child < len_index:
        ic = index_l[child]
        if idx < ic:
            pos = child
        else:
            idx = idx - ic
            pos = child + 1
        child = (pos << 1) + 1
    off = slf._offset
    return (pos - off, idx)


def getpop_obj(slf, lists, index):
    """The two shortcut checks of `__getitem__` and `pop` for a non-int
    index, then `_pos`. Returns the (sublist, position object) to index."""
    first = nth(lists, 0)
    if 0 <= index and index < len(first):
        return (0, index)
    len_last = len(nth(lists, -1))
    if -len_last < index and index < 0:
        return (len(lists) - 1, len_last + index)
    return pos_obj(slf, lists, index)


def type_err():
    return TypeError('list indices must be integers or slices')


def slice_indices(s, len_):
    if len_ < 0:
        raise ValueError('length should not be negative')
    return s.indices(len_)


def get_i(slf, lists, i):
    if i == 0:
        return nth(nth(lists, 0), 0)
    elif i == -1:
        return nth(nth(lists, -1), -1)
    first = nth(lists, 0)
    if 0 <= i and i < len(first):
        return first[i]
    last = nth(lists, -1)
    len_last = len(last)
    if -len_last < i and i < 0:
        return last[len_last + i]
    p, x = pos_of(slf, i)
    return lists[p][x]


def get_range(slf, lists, start, stop, len_):
    """Values at positions [start, stop) with step 1 and start < stop."""
    if start == 0 and stop == len_:
        return concat_all(lists)
    sp, si = pos_of(slf, start)
    start_list = lists[sp]
    stop_idx = si + (stop - start)
    if len(start_list) >= stop_idx:
        return start_list[si:stop_idx]
    if stop == len_:
        stop_pos = len(lists) - 1
        stop_idx = len(lists[stop_pos])
    else:
        stop_pos, stop_idx = pos_of(slf, stop)
    result = start_list[si:len(start_list)]
    for p in range(sp + 1, stop_pos):
        result.extend(lists[p])
    last = lists[stop_pos]
    result.extend(last[0:stop_idx])
    return result


def get_slice(slf, s):
    lists = slf._lists
    len_ = slf._len
    start, stop, step = slice_indices(s, len_)
    return get_slice_i(slf, lists, start, stop, step, len_)


def get_slice_i(slf, lists, start, stop, step, len_):
    if step == 1 and start < stop:
        return get_range(slf, lists, start, stop, len_)
    if step == -1 and start > stop:
        r = get_slice_i(slf, lists, stop + 1, start + 1, 1, len_)
        r.reverse()
        return r
    out = []
    i = start
    while (step > 0 and i < stop) or (step < 0 and i > stop):
        out.append(get_i_checked(slf, lists, i, len_))
        i += step
    return out


def get_i_checked(slf, lists, i, len_):
    if len_ == 0:
        raise IndexError('list index out of range')
    return get_i(slf, lists, i)


def sorted_values(slf, iterable, keyed):
    values = list(iterable)
    sort_list(slf, values, keyed)
    return values


def sort_list(slf, values, keyed):
    if keyed:
        values.sort(key=slf._key)
    elif not sort_exact_ints(values):
        values.sort()


def sort_exact_ints(values):
    """Stable sort by native key when every element is an exact int that
    fits in i64. Returns False (list untouched) otherwise."""
    n = len(values)
    if n < 32:
        return False
    keys = []
    for item in values:
        if type(item) is not int:
            return False
        if not _fits_i64(item):
            return False
        keys.append(item)
    if all(keys[w] <= keys[w + 1] for w in range(n - 1)):
        return True
    order = list(range(n))
    order.sort(key=keys.__getitem__)
    items = [values[i] for i in order]
    values[0:n] = items
    return True


def add_value(slf, value, keyed):
    lists = slf._lists
    maxes = slf._maxes
    if keyed:
        keys = slf._keys
        key = slf._key(value)
        if len(maxes) > 0:
            pos = bis_right(maxes, key)
            if pos == len(maxes):
                pos -= 1
                lists[pos].append(value)
                keys[pos].append(key)
                maxes[pos] = key
            else:
                kp = keys[pos]
                idx = bis_right(kp, key)
                lists[pos].insert(idx, value)
                kp.insert(idx, key)
            expand_with(slf, lists, keys, pos, True)
        else:
            lists.append([value])
            keys.append([key])
            maxes.append(key)
    elif len(maxes) > 0:
        pos = bis_right(maxes, value)
        if pos == len(maxes):
            pos -= 1
            lists[pos].append(value)
            maxes[pos] = value
        else:
            lp = lists[pos]
            idx = bis_right(lp, value)
            lp.insert(idx, value)
        expand_with(slf, lists, lists, pos, False)
    else:
        lists.append([value])
        maxes.append(value)
    set_len(slf, 1)


def update_values(slf, iterable, keyed):
    lists = slf._lists
    maxes = slf._maxes
    values = sorted_values(slf, iterable, keyed)
    if len(maxes) > 0:
        len_ = slf._len
        if len(values) * 4 >= len_:
            lists.append(values)
            values = concat_all(lists)
            sort_list(slf, values, keyed)
            slf._clear()
        else:
            for v in values:
                add_value(slf, v, keyed)
            return
    load = slf._load
    n = len(values)
    step = load
    p = 0
    while p < n:
        lists.append(values[p:p + step])
        p += step
    if keyed:
        keys = slf._keys
        keyf = slf._key
        for l in lists:
            kl = []
            for v in l:
                kl.append(keyf(v))
            keys.append(kl)
        for k in keys:
            maxes.append(nth(k, -1))
    else:
        for l in lists:
            maxes.append(nth(l, -1))
    slf._len = n
    clear_list(slf._index)


def key_find(slf, value):
    """(pos, idx) of the first entry whose key equals `key` and value equals
    `value`. None when not found."""
    maxes = slf._maxes
    if len(maxes) == 0:
        return None
    key = slf._key(value)
    pos = bis_left(maxes, key)
    if pos == len(maxes):
        return None
    lists = slf._lists
    keys = slf._keys
    idx = bis_left(keys[pos], key)
    len_keys = len(keys)
    len_sublist = len(keys[pos])
    while True:
        if keys[pos][idx] != key:
            return None
        if eq(lists[pos][idx], value):
            return (pos, idx)
        idx += 1
        if idx == len_sublist:
            pos += 1
            if pos == len_keys:
                return None
            len_sublist = len(keys[pos])
            idx = 0


def plain_find(slf, value):
    """Unkeyed lookup: (pos, idx, found); None when pos runs off the end."""
    maxes = slf._maxes
    if len(maxes) == 0:
        return None
    pos = bis_left(maxes, value)
    if pos == len(maxes):
        return None
    lp = slf._lists[pos]
    idx = bis_left(lp, value)
    found = eq(lp[idx], value)
    return (pos, idx, found)


def not_in(value, is_):
    r = repr(value)
    if is_:
        return ValueError('%s is not in list' % (r,))
    return ValueError('%s not in list' % (r,))


def islice_lists(lists, min_pos, min_idx, max_pos, max_idx, reverse):
    out = []
    if min_pos < max_pos or (min_pos == max_pos and min_idx < max_idx):
        if min_pos == max_pos:
            l = lists[min_pos]
            out.extend(l[min_idx:max_idx])
        else:
            l = lists[min_pos]
            out.extend(l[min_idx:len(l)])
            for p in range(min_pos + 1, max_pos):
                out.extend(lists[p])
            l = lists[max_pos]
            out.extend(l[0:max_idx])
        if reverse:
            out.reverse()
    return iter(out)


def empty_iter():
    return iter(())


def irange_impl(slf, ord_, minimum, maximum, inclusive, reverse):
    maxes = slf._maxes
    if len(maxes) == 0:
        return empty_iter()
    if minimum is None:
        min_pos = 0
        min_idx = 0
    elif inclusive[0]:
        min_pos = bis_left(maxes, minimum)
        if min_pos == len(maxes):
            return empty_iter()
        min_idx = bis_left(ord_[min_pos], minimum)
    else:
        min_pos = bis_right(maxes, minimum)
        if min_pos == len(maxes):
            return empty_iter()
        min_idx = bis_right(ord_[min_pos], minimum)
    if maximum is None:
        max_pos = len(maxes) - 1
        max_idx = len(ord_[max_pos])
    elif inclusive[1]:
        max_pos = bis_right(maxes, maximum)
        if max_pos == len(maxes):
            max_pos -= 1
            max_idx = len(ord_[max_pos])
        else:
            max_idx = bis_right(ord_[max_pos], maximum)
    else:
        max_pos = bis_left(maxes, maximum)
        if max_pos == len(maxes):
            max_pos -= 1
            max_idx = len(ord_[max_pos])
        else:
            max_idx = bis_left(ord_[max_pos], maximum)
    lists = slf._lists
    return islice_lists(lists, min_pos, min_idx, max_pos, max_idx, reverse)


def bisect_impl(slf, ord_, value, right):
    maxes = slf._maxes
    if len(maxes) == 0:
        return 0
    pos = bis_right(maxes, value) if right else bis_left(maxes, value)
    if pos == len(maxes):
        return slf._len
    sl = ord_[pos]
    idx = bis_right(sl, value) if right else bis_left(sl, value)
    return loc(slf, pos, idx)


def _extract_i64(o):
    v = _as_index(o)
    if not _fits_i64(v):
        raise OverflowError('Python int too large to convert to C long')
    return v


def norm_bounds(len_, start, stop):
    if start is None:
        start = 0
    else:
        s = to_idx(start)
        start = _extract_i64(start) if s is None else s
    if start < 0:
        start += len_
    if start < 0:
        start = 0
    if stop is None:
        stop = len_
    else:
        s = to_idx(stop)
        stop = _extract_i64(stop) if s is None else s
    if stop < 0:
        stop += len_
    if stop > len_:
        stop = len_
    return (start, stop)


# Module functions called by the Python layer.


def set_list_classes(plain, keyed):
    """Called once by the Python layer with the two list classes."""
    global _CLASSES
    if _CLASSES is None:
        _CLASSES = (plain, keyed)


def add(slf, value):
    add_value(slf, value, is_keyed(slf))


def update(slf, iterable):
    update_values(slf, iterable, is_keyed(slf))


def _update(slf, iterable):
    update_values(slf, iterable, is_keyed(slf))


def _expand(slf, pos):
    expand(slf, pos, is_keyed(slf))


def _delete(slf, pos, idx):
    delete(slf, pos, idx, is_keyed(slf))


def _build_index(slf):
    build_index(slf)


def _loc(slf, pos, idx):
    return loc(slf, pos, idx)


def _pos(slf, idx):
    return pos_of(slf, idx)


def __contains__(slf, value):
    if is_keyed(slf):
        return key_find(slf, value) is not None
    r = plain_find(slf, value)
    return r is not None and bool(r[2])


def discard(slf, value):
    if is_keyed(slf):
        r = key_find(slf, value)
        if r is not None:
            delete(slf, r[0], r[1], True)
    else:
        r = plain_find(slf, value)
        if r is not None and r[2]:
            delete(slf, r[0], r[1], False)


def remove(slf, value):
    if is_keyed(slf):
        r = key_find(slf, value)
        if r is not None:
            delete(slf, r[0], r[1], True)
        else:
            raise not_in(value, False)
    else:
        r = plain_find(slf, value)
        if r is not None and r[2]:
            delete(slf, r[0], r[1], False)
        else:
            raise not_in(value, False)


def sd_setitem(slf, key, value):
    """SortedDict.__setitem__: add the key to the sorted list when new, then store."""
    if not dict.__contains__(slf, key):
        lst = slf._list
        add_value(lst, key, is_keyed(lst))
    dict.__setitem__(slf, key, value)


_MISSING = object()


def sd_pop(slf, key, default, not_given):
    """SortedDict.pop: remove the key from the sorted list and the dict."""
    if dict.__contains__(slf, key):
        lst = slf._list
        remove(lst, key)
        v = dict.get(slf, key, _MISSING)
        if v is _MISSING:
            raise KeyError(key)
        dict.__delitem__(slf, key)
        return v
    elif default is not_given:
        raise KeyError(key)
    else:
        return default


def __delitem__(slf, index):
    keyed = is_keyed(slf)
    if isinstance(index, slice):
        len_ = slf._len
        start, stop, step = slice_indices(index, len_)
        if step == 1 and start < stop:
            if start == 0 and stop == len_:
                slf._clear()
                return
            elif len_ <= 8 * (stop - start):
                lists = slf._lists
                values = get_slice_i(slf, lists, 0, start, 1, len_)
                if stop < len_:
                    values.extend(get_slice_i(slf, lists, stop, len_, 1, len_))
                slf._clear()
                slf._update(values)
                return
        idxs = []
        i = start
        while (step > 0 and i < stop) or (step < 0 and i > stop):
            idxs.append(i)
            i += step
        if step > 0:
            idxs.reverse()
        for i in idxs:
            p, x = pos_of(slf, i)
            delete(slf, p, x, keyed)
        return
    i = to_idx(index)
    if i is None:
        lists = slf._lists
        p, x = pos_obj(slf, lists, index)
        if keyed:
            kp = slf._keys[p]
            lists[p]
            target = kp
        else:
            target = lists[p]
        del target[x]
        raise type_err()
    p, x = pos_of(slf, i)
    delete(slf, p, x, keyed)


def __getitem__(slf, index):
    if isinstance(index, slice):
        return get_slice(slf, index)
    return get_int(slf, index)


def _getitem(slf, index):
    return __getitem__(slf, index)


def __setitem__(slf, index, value):
    raise NotImplementedError('use ``del sl[index]`` and ``sl.add(value)`` instead')


def reverse(slf):
    raise NotImplementedError('use ``reversed(sl)`` instead')


def append(slf, value):
    raise NotImplementedError('use ``sl.add(value)`` instead')


def extend(slf, values):
    raise NotImplementedError('use ``sl.update(values)`` instead')


def insert(slf, index, value):
    raise NotImplementedError('use ``sl.add(value)`` instead')


def islice(slf, start=None, stop=None, reverse=None):
    len_ = slf._len
    if len_ == 0:
        return empty_iter()
    start, stop, _step = slice_indices(slice(start, stop), len_)
    if start >= stop:
        return empty_iter()
    min_pos, min_idx = pos_of(slf, start)
    lists = slf._lists
    if stop == len_:
        max_pos, max_idx = len(lists) - 1, len(nth(lists, -1))
    else:
        max_pos, max_idx = pos_of(slf, stop)
    return islice_lists(lists, min_pos, min_idx, max_pos, max_idx,
                        truthy(reverse))


def _islice(slf, min_pos, min_idx, max_pos, max_idx, reverse):
    lists = slf._lists
    return islice_lists(lists, min_pos, min_idx, max_pos, max_idx,
                        bool(reverse))


def irange(slf, minimum, maximum, inclusive, reverse=None):
    keyed = is_keyed(slf)
    if keyed:
        keyf = slf._key
        if minimum is not None:
            minimum = keyf(minimum)
        if maximum is not None:
            maximum = keyf(maximum)
    ord_ = order_list(slf, keyed)
    return irange_impl(slf, ord_, minimum, maximum, inclusive, truthy(reverse))


def bisect_left(slf, value):
    keyed = is_keyed(slf)
    ord_ = order_list(slf, keyed)
    if keyed:
        k = slf._key(value)
        return bisect_impl(slf, ord_, k, False)
    return bisect_impl(slf, ord_, value, False)


def bisect_right(slf, value):
    keyed = is_keyed(slf)
    ord_ = order_list(slf, keyed)
    if keyed:
        k = slf._key(value)
        return bisect_impl(slf, ord_, k, True)
    return bisect_impl(slf, ord_, value, True)


def bisect(slf, value):
    return bisect_right(slf, value)


def _bisect_right(slf, value):
    return bisect_right(slf, value)


def count(slf, value):
    maxes = slf._maxes
    if len(maxes) == 0:
        return 0
    if is_keyed(slf):
        key = slf._key(value)
        pos = bis_left(maxes, key)
        if pos == len(maxes):
            return 0
        lists = slf._lists
        keys = slf._keys
        idx = bis_left(keys[pos], key)
        total = 0
        len_keys = len(keys)
        len_sublist = len(keys[pos])
        while True:
            if keys[pos][idx] != key:
                return total
            if eq(lists[pos][idx], value):
                total += 1
            idx += 1
            if idx == len_sublist:
                pos += 1
                if pos == len_keys:
                    return total
                len_sublist = len(keys[pos])
                idx = 0
    pos_left = bis_left(maxes, value)
    if pos_left == len(maxes):
        return 0
    lists = slf._lists
    idx_left = bis_left(lists[pos_left], value)
    pos_right = bis_right(maxes, value)
    if pos_right == len(maxes):
        len_ = slf._len
        return len_ - loc(slf, pos_left, idx_left)
    idx_right = bis_right(lists[pos_right], value)
    if pos_left == pos_right:
        return idx_right - idx_left
    right = loc(slf, pos_right, idx_right)
    left = loc(slf, pos_left, idx_left)
    return right - left


def copy(slf):
    cls = type(slf)
    if is_keyed(slf):
        return cls(slf, key=slf._key)
    return cls(slf)


def __copy__(slf):
    return copy(slf)


def pop(slf, index):
    keyed = is_keyed(slf)
    if slf._len == 0:
        raise IndexError('pop index out of range')
    lists = slf._lists
    i = to_idx(index)
    if i is None:
        i = eq_zero_or_last(index)
        if i is None:
            p, x = getpop_obj(slf, lists, index)
            val = lists[p][x]
            delete(slf, p, _as_index(x), keyed)
            return val
    index = i
    if index == 0:
        val = nth(nth(lists, 0), 0)
        delete(slf, 0, 0, keyed)
        return val
    if index == -1:
        pos = len(lists) - 1
        lp = lists[pos]
        loc_ = len(lp) - 1
        val = nth(lp, loc_)
        delete(slf, pos, loc_, keyed)
        return val
    first = nth(lists, 0)
    if 0 <= index and index < len(first):
        val = first[index]
        delete(slf, 0, index, keyed)
        return val
    len_last = len(nth(lists, -1))
    if -len_last < index and index < 0:
        pos = len(lists) - 1
        l = len_last + index
        val = lists[pos][l]
        delete(slf, pos, l, keyed)
        return val
    pos, idx = pos_of(slf, index)
    val = lists[pos][idx]
    delete(slf, pos, idx, keyed)
    return val


def index(slf, value, start=None, stop=None):
    len_ = slf._len
    if len_ == 0:
        raise not_in(value, True)
    start, stop = norm_bounds(len_, start, stop)
    if stop <= start:
        raise not_in(value, True)
    maxes = slf._maxes
    lists = slf._lists
    if is_keyed(slf):
        key = slf._key(value)
        pos = bis_left(maxes, key)
        if pos == len(maxes):
            raise not_in(value, True)
        stop = stop - 1
        keys = slf._keys
        idx = bis_left(keys[pos], key)
        len_keys = len(keys)
        len_sublist = len(keys[pos])
        while True:
            if keys[pos][idx] != key:
                raise not_in(value, True)
            if eq(lists[pos][idx], value):
                l = loc(slf, pos, idx)
                if start <= l and l <= stop:
                    return l
                elif l > stop:
                    break
            idx += 1
            if idx == len_sublist:
                pos += 1
                if pos == len_keys:
                    raise not_in(value, True)
                len_sublist = len(keys[pos])
                idx = 0
        raise not_in(value, True)
    pos_left = bis_left(maxes, value)
    if pos_left == len(maxes):
        raise not_in(value, True)
    lp = lists[pos_left]
    idx_left = bis_left(lp, value)
    if lp[idx_left] != value:
        raise not_in(value, True)
    stop = stop - 1
    left = loc(slf, pos_left, idx_left)
    if start <= left:
        if left <= stop:
            return left
    else:
        right = _extract_i64(slf._bisect_right(value)) - 1
        if start <= right:
            return start
    raise not_in(value, True)


def irange_key(slf, min_key, max_key, inclusive, reverse=None):
    ord_ = slf._keys
    return irange_impl(slf, ord_, min_key, max_key, inclusive, truthy(reverse))


def _irange_key(slf, min_key, max_key, inclusive, reverse=None):
    return irange_key(slf, min_key, max_key, inclusive, reverse)


def bisect_key_left(slf, key):
    return bisect_impl(slf, slf._keys, key, False)


def _bisect_key_left(slf, key):
    return bisect_key_left(slf, key)


def bisect_key_right(slf, key):
    return bisect_impl(slf, slf._keys, key, True)


def _bisect_key_right(slf, key):
    return bisect_key_right(slf, key)


def bisect_key(slf, key):
    return bisect_key_right(slf, key)
