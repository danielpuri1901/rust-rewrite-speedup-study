#![forbid(unsafe_code)]
//! Rust core of the sorted list. The storage stays in live Python lists that
//! are attributes of the instance; these functions own the algorithms.

use pyo3::exceptions::{PyIndexError, PyKeyError, PyNotImplementedError, PyValueError};
use pyo3::intern;
use pyo3::prelude::*;
use pyo3::sync::GILOnceCell;
use pyo3::types::{PyDict, PyFloat, PyInt, PyIterator, PyList, PySlice, PyTuple, PyType};
use pyo3::PyTypeInfo;

type R<T> = PyResult<T>;

fn ga<'py>(o: &Bound<'py, PyAny>, name: &Bound<'py, pyo3::types::PyString>) -> R<Bound<'py, PyAny>> {
    o.getattr(name)
}

fn gl<'py>(o: &Bound<'py, PyAny>, name: &Bound<'py, pyo3::types::PyString>) -> R<Bound<'py, PyList>> {
    Ok(o.getattr(name)?.downcast_into::<PyList>()?)
}

fn gi(o: &Bound<'_, PyAny>, name: &Bound<'_, pyo3::types::PyString>) -> R<isize> {
    o.getattr(name)?.extract::<isize>()
}

fn sub<'py>(l: &Bound<'py, PyList>, i: usize) -> R<Bound<'py, PyList>> {
    Ok(l.get_item(i)?.downcast_into::<PyList>()?)
}

/// Python-style indexing with negative indices.
fn nth<'py>(l: &Bound<'py, PyList>, i: isize) -> R<Bound<'py, PyAny>> {
    let n = l.len() as isize;
    let j = if i < 0 { i + n } else { i };
    if j < 0 || j >= n {
        return Err(PyIndexError::new_err("list index out of range"));
    }
    l.get_item(j as usize)
}

fn nth_sub<'py>(l: &Bound<'py, PyList>, i: isize) -> R<Bound<'py, PyList>> {
    Ok(nth(l, i)?.downcast_into::<PyList>()?)
}

/// `a < b` with the result of Python's rich comparison. Exact ints and exact
/// floats compare natively, which gives the same answer as Python.
#[inline]
fn lt(a: &Bound<'_, PyAny>, b: &Bound<'_, PyAny>) -> R<bool> {
    if a.is_exact_instance_of::<PyInt>() && b.is_exact_instance_of::<PyInt>() {
        if let (Ok(x), Ok(y)) = (a.extract::<i64>(), b.extract::<i64>()) {
            return Ok(x < y);
        }
    } else if a.is_exact_instance_of::<PyFloat>() && b.is_exact_instance_of::<PyFloat>() {
        let x = a.downcast::<PyFloat>()?.value();
        let y = b.downcast::<PyFloat>()?.value();
        return Ok(x < y);
    }
    a.lt(b)
}

/// `a == b` with the result of Python's rich comparison (no identity shortcut).
#[inline]
fn eq(a: &Bound<'_, PyAny>, b: &Bound<'_, PyAny>) -> R<bool> {
    if a.is_exact_instance_of::<PyInt>() && b.is_exact_instance_of::<PyInt>() {
        if let (Ok(x), Ok(y)) = (a.extract::<i64>(), b.extract::<i64>()) {
            return Ok(x == y);
        }
    }
    a.eq(b)
}

/// The probe of a bisection, converted once when it is an exact int.
fn probe_int(x: &Bound<'_, PyAny>) -> Option<i64> {
    if x.is_exact_instance_of::<PyInt>() {
        x.extract::<i64>().ok()
    } else {
        None
    }
}

/// `item < x` (right == false) or `x < item` (right == true).
#[inline]
fn cmp_probe(item: &Bound<'_, PyAny>, x: &Bound<'_, PyAny>, px: Option<i64>, right: bool) -> R<bool> {
    if let Some(xv) = px {
        if item.is_exact_instance_of::<PyInt>() {
            if let Ok(iv) = item.extract::<i64>() {
                return Ok(if right { xv < iv } else { iv < xv });
            }
        }
    }
    if right {
        lt(x, item)
    } else {
        lt(item, x)
    }
}

fn bis_left(a: &Bound<'_, PyList>, x: &Bound<'_, PyAny>) -> R<usize> {
    let px = probe_int(x);
    let (mut lo, mut hi) = (0usize, a.len());
    while lo < hi {
        let mid = (lo + hi) / 2;
        let item = a.get_item(mid)?;
        if cmp_probe(&item, x, px, false)? {
            lo = mid + 1;
        } else {
            hi = mid;
        }
    }
    Ok(lo)
}

fn bis_right(a: &Bound<'_, PyList>, x: &Bound<'_, PyAny>) -> R<usize> {
    let px = probe_int(x);
    let (mut lo, mut hi) = (0usize, a.len());
    while lo < hi {
        let mid = (lo + hi) / 2;
        let item = a.get_item(mid)?;
        if cmp_probe(&item, x, px, true)? {
            hi = mid;
        } else {
            lo = mid + 1;
        }
    }
    Ok(lo)
}

fn clear_list(l: &Bound<'_, PyList>) -> R<()> {
    let n = l.len();
    if n > 0 {
        l.del_slice(0, n)?;
    }
    Ok(())
}

fn add_int(l: &Bound<'_, PyList>, i: usize, d: isize) -> R<()> {
    let v: isize = l.get_item(i)?.extract()?;
    l.set_item(i, v + d)
}

/// Convert an index object to i64, clamping huge ints. None if not an int.
fn to_idx(o: &Bound<'_, PyAny>) -> R<Option<i64>> {
    if !o.is_instance_of::<PyInt>() {
        return Ok(None);
    }
    match o.extract::<i64>() {
        Ok(v) => Ok(Some(v)),
        Err(_) => {
            if o.lt(0)? {
                Ok(Some(i64::MIN / 4))
            } else {
                Ok(Some(i64::MAX / 4))
            }
        }
    }
}

fn truthy(o: Option<&Bound<'_, PyAny>>) -> R<bool> {
    match o {
        Some(v) => v.is_truthy(),
        None => Ok(false),
    }
}

fn is_keyed(slf: &Bound<'_, PyAny>) -> bool {
    let py = slf.py();
    let t = slf.get_type();
    match CLASSES.get(py) {
        Some((plain, keyed)) => {
            if t.is(plain) {
                false
            } else if t.is(keyed) {
                true
            } else {
                t.is_subclass(keyed.bind(py)).unwrap_or(false)
            }
        }
        None => false,
    }
}

/// The list used for ordering: `_keys` for key lists, `_lists` otherwise.
fn order_list<'py>(slf: &Bound<'py, PyAny>, keyed: bool) -> R<Bound<'py, PyList>> {
    let py = slf.py();
    if keyed {
        gl(slf, intern!(py, "_keys"))
    } else {
        gl(slf, intern!(py, "_lists"))
    }
}

fn set_len(slf: &Bound<'_, PyAny>, d: isize) -> R<()> {
    let py = slf.py();
    let n = gi(slf, intern!(py, "_len"))?;
    slf.setattr(intern!(py, "_len"), n + d)
}

fn expand(slf: &Bound<'_, PyAny>, pos: usize, keyed: bool) -> R<()> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let ord = order_list(slf, keyed)?;
    expand_with(slf, &lists, &ord, pos, keyed)
}

fn expand_with<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, ord: &Bound<'py, PyList>, pos: usize, keyed: bool) -> R<()> {
    let py = slf.py();
    let load = gi(slf, intern!(py, "_load"))?;
    let index = gl(slf, intern!(py, "_index"))?;
    let lists = lists.clone();
    let ord = ord.clone();
    if (sub(&ord, pos)?.len() as isize) > (load << 1) {
        let maxes = gl(slf, intern!(py, "_maxes"))?;
        let lp = sub(&lists, pos)?;
        let n = lp.len();
        let l = load as usize;
        let half = lp.get_slice(l, n);
        lp.del_slice(l, n)?;
        if keyed {
            let kp = sub(&ord, pos)?;
            let kn = kp.len();
            let half_keys = kp.get_slice(l, kn);
            kp.del_slice(l, kn)?;
            maxes.set_item(pos, nth(&kp, -1)?)?;
            lists.insert(pos + 1, &half)?;
            ord.insert(pos + 1, &half_keys)?;
            maxes.insert(pos + 1, nth(&half_keys, -1)?)?;
        } else {
            maxes.set_item(pos, nth(&lp, -1)?)?;
            lists.insert(pos + 1, &half)?;
            maxes.insert(pos + 1, nth(&half, -1)?)?;
        }
        clear_list(&index)?;
    } else if index.len() > 0 {
        let mut child = gi(slf, intern!(py, "_offset"))? + pos as isize;
        while child != 0 {
            add_int(&index, child as usize, 1)?;
            child = (child - 1) >> 1;
        }
        add_int(&index, 0, 1)?;
    }
    Ok(())
}

fn delete(slf: &Bound<'_, PyAny>, pos: usize, idx: usize, keyed: bool) -> R<()> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    let index = gl(slf, intern!(py, "_index"))?;
    let ord = order_list(slf, keyed)?;
    let op = sub(&ord, pos)?;
    let lp = sub(&lists, pos)?;
    op.del_item(idx)?;
    if keyed {
        lp.del_item(idx)?;
    }
    set_len(slf, -1)?;
    let lpos = op.len() as isize;
    let load = gi(slf, intern!(py, "_load"))?;
    if lpos > (load >> 1) {
        maxes.set_item(pos, nth(&op, -1)?)?;
        if index.len() > 0 {
            let mut child = gi(slf, intern!(py, "_offset"))? + pos as isize;
            while child > 0 {
                add_int(&index, child as usize, -1)?;
                child = (child - 1) >> 1;
            }
            add_int(&index, 0, -1)?;
        }
    } else if ord.len() > 1 {
        let pos = if pos == 0 { 1 } else { pos };
        let prev = pos - 1;
        if keyed {
            sub(&ord, prev)?.call_method1(intern!(py, "extend"), (sub(&ord, pos)?,))?;
        }
        sub(&lists, prev)?.call_method1(intern!(py, "extend"), (sub(&lists, pos)?,))?;
        maxes.set_item(prev, nth(&sub(&ord, prev)?, -1)?)?;
        lists.del_item(pos)?;
        if keyed {
            ord.del_item(pos)?;
        }
        maxes.del_item(pos)?;
        clear_list(&index)?;
        expand_with(slf, &lists, &ord, prev, keyed)?;
    } else if lpos > 0 {
        maxes.set_item(pos, nth(&op, -1)?)?;
    } else {
        lists.del_item(pos)?;
        if keyed {
            ord.del_item(pos)?;
        }
        maxes.del_item(pos)?;
        clear_list(&index)?;
    }
    Ok(())
}

fn build_index(slf: &Bound<'_, PyAny>) -> R<()> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let index = gl(slf, intern!(py, "_index"))?;
    let mut row0: Vec<isize> = Vec::with_capacity(lists.len());
    for l in lists.iter() {
        row0.push(l.len()? as isize);
    }
    let off = intern!(py, "_offset");
    if row0.len() == 1 {
        let n = index.len();
        index.set_slice(0, n, PyList::new(py, &row0)?.as_any())?;
        return slf.setattr(off, 0);
    }
    let pairs = |r: &Vec<isize>| -> Vec<isize> { r.chunks_exact(2).map(|c| c[0] + c[1]).collect() };
    let mut row1 = pairs(&row0);
    if row0.len() & 1 == 1 {
        row1.push(*row0.last().unwrap());
    }
    if row1.len() == 1 {
        let mut all = row1.clone();
        all.extend(&row0);
        let n = index.len();
        index.set_slice(0, n, PyList::new(py, &all)?.as_any())?;
        return slf.setattr(off, 1);
    }
    if row1.is_empty() {
        return Err(PyValueError::new_err("math domain error"));
    }
    let lg = ((row1.len() - 1) as f64).ln() / 2f64.ln();
    let size: isize = 1isize << ((lg as i64) + 1);
    while (row1.len() as isize) < size {
        row1.push(0);
    }
    let mut tree = vec![row0, row1];
    while tree.last().unwrap().len() > 1 {
        let row = pairs(tree.last().unwrap());
        tree.push(row);
    }
    for row in tree.iter().rev() {
        for v in row {
            index.append(*v)?;
        }
    }
    slf.setattr(off, size * 2 - 1)
}

fn loc(slf: &Bound<'_, PyAny>, pos: usize, idx: usize) -> R<usize> {
    if pos == 0 {
        return Ok(idx);
    }
    let py = slf.py();
    let index = gl(slf, intern!(py, "_index"))?;
    if index.len() == 0 {
        build_index(slf)?;
    }
    let mut total: isize = 0;
    let mut p = pos as isize + gi(slf, intern!(py, "_offset"))?;
    while p != 0 {
        if p & 1 == 0 {
            total += index.get_item((p - 1) as usize)?.extract::<isize>()?;
        }
        p = (p - 1) >> 1;
    }
    Ok((total + idx as isize) as usize)
}

fn pos_of(slf: &Bound<'_, PyAny>, idx: i64) -> R<(usize, usize)> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let len = gi(slf, intern!(py, "_len"))? as i64;
    let mut idx = idx;
    if idx < 0 {
        let last_len = nth_sub(&lists, -1)?.len() as i64;
        if -idx <= last_len {
            return Ok((lists.len() - 1, (last_len + idx) as usize));
        }
        idx += len;
        if idx < 0 {
            return Err(PyIndexError::new_err("list index out of range"));
        }
    } else if idx >= len {
        return Err(PyIndexError::new_err("list index out of range"));
    }
    if idx < nth_sub(&lists, 0)?.len() as i64 {
        return Ok((0, idx as usize));
    }
    let index = gl(slf, intern!(py, "_index"))?;
    if index.len() == 0 {
        build_index(slf)?;
    }
    let mut pos: i64 = 0;
    let mut child: i64 = 1;
    let len_index = index.len() as i64;
    while child < len_index {
        let ic: i64 = index.get_item(child as usize)?.extract()?;
        if idx < ic {
            pos = child;
        } else {
            idx -= ic;
            pos = child + 1;
        }
        child = (pos << 1) + 1;
    }
    let off = gi(slf, intern!(py, "_offset"))? as i64;
    Ok(((pos - off) as usize, idx as usize))
}

fn concat_all<'py>(lists: &Bound<'py, PyList>) -> R<Bound<'py, PyList>> {
    let out = PyList::empty(lists.py());
    for l in lists.iter() {
        out.call_method1(intern!(lists.py(), "extend"), (l,))?;
    }
    Ok(out)
}

fn get_int<'py>(slf: &Bound<'py, PyAny>, index: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let len = gi(slf, intern!(py, "_len"))?;
    if len == 0 {
        return Err(PyIndexError::new_err("list index out of range"));
    }
    let i = match to_idx(index)? {
        Some(i) => i,
        None => match eq_zero_or_last(index)? {
            Some(i) => i,
            None => {
                let (p, x) = getpop_obj(slf, &lists, index)?;
                return sub(&lists, p)?.as_any().get_item(&x);
            }
        },
    };
    get_i(slf, &lists, i)
}

/// For a non-int index: Some(0) when `index == 0`, Some(-1) when `index == -1`.
fn eq_zero_or_last(index: &Bound<'_, PyAny>) -> R<Option<i64>> {
    if index.eq(0)? {
        return Ok(Some(0));
    }
    if index.eq(-1)? {
        return Ok(Some(-1));
    }
    Ok(None)
}

/// The error that `_pos(index)` followed by list indexing gives for a
/// non-int index such as a float: IndexError when out of range, TypeError
/// otherwise (a float position cannot index a list).
fn pos_obj<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, index: &Bound<'py, PyAny>) -> R<(usize, Bound<'py, PyAny>)> {
    let py = slf.py();
    let len = ga(slf, intern!(py, "_len"))?;
    let mut idx = index.clone();
    if idx.lt(0)? {
        let last_len = nth_sub(lists, -1)?.len();
        if idx.neg()?.le(last_len)? {
            return Ok((lists.len() - 1, pint(py, last_len as i64)?.add(&idx)?));
        }
        idx = idx.add(&len)?;
        if idx.lt(0)? {
            return Err(PyIndexError::new_err("list index out of range"));
        }
    } else if idx.ge(&len)? {
        return Err(PyIndexError::new_err("list index out of range"));
    }
    if idx.lt(nth_sub(lists, 0)?.len())? {
        return Ok((0, idx));
    }
    let index_l = gl(slf, intern!(py, "_index"))?;
    if index_l.len() == 0 {
        build_index(slf)?;
    }
    let (mut pos, mut child) = (0usize, 1usize);
    let len_index = index_l.len();
    while child < len_index {
        let ic = index_l.get_item(child)?;
        if idx.lt(&ic)? {
            pos = child;
        } else {
            idx = idx.sub(&ic)?;
            pos = child + 1;
        }
        child = (pos << 1) + 1;
    }
    let off = gi(slf, intern!(py, "_offset"))?;
    Ok(((pos as isize - off) as usize, idx))
}

/// The two shortcut checks of `__getitem__` and `pop` for a non-int index,
/// then `_pos`. Returns the (sublist, position object) to index.
fn getpop_obj<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, index: &Bound<'py, PyAny>) -> R<(usize, Bound<'py, PyAny>)> {
    let py = slf.py();
    let first = nth_sub(lists, 0)?;
    if pint(py, 0)?.le(index)? && index.lt(first.len())? {
        return Ok((0, index.clone()));
    }
    let len_last = nth_sub(lists, -1)?.len();
    if pint(py, -(len_last as i64))?.lt(index)? && index.lt(0)? {
        return Ok((lists.len() - 1, pint(py, len_last as i64)?.add(index)?));
    }
    pos_obj(slf, lists, index)
}

fn type_err() -> PyErr {
    pyo3::exceptions::PyTypeError::new_err("list indices must be integers or slices")
}

fn slice_indices(s: &Bound<'_, PySlice>, len: isize) -> R<pyo3::types::PySliceIndices> {
    if len < 0 {
        return Err(PyValueError::new_err("length should not be negative"));
    }
    s.indices(len)
}

fn get_i<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, i: i64) -> R<Bound<'py, PyAny>> {
    if i == 0 {
        return nth(&nth_sub(lists, 0)?, 0);
    } else if i == -1 {
        return nth(&nth_sub(lists, -1)?, -1);
    }
    let first = nth_sub(lists, 0)?;
    if 0 <= i && i < first.len() as i64 {
        return first.get_item(i as usize);
    }
    let last = nth_sub(lists, -1)?;
    let len_last = last.len() as i64;
    if -len_last < i && i < 0 {
        return last.get_item((len_last + i) as usize);
    }
    let (p, x) = pos_of(slf, i)?;
    sub(lists, p)?.get_item(x)
}

/// Values at positions [start, stop) with step 1 and start < stop.
fn get_range<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, start: i64, stop: i64, len: i64) -> R<Bound<'py, PyList>> {
    if start == 0 && stop == len {
        return concat_all(lists);
    }
    let (sp, si) = pos_of(slf, start)?;
    let start_list = sub(lists, sp)?;
    let stop_idx = si + (stop - start) as usize;
    if start_list.len() >= stop_idx {
        return Ok(start_list.get_slice(si, stop_idx));
    }
    let (stop_pos, stop_idx) = if stop == len {
        let p = lists.len() - 1;
        (p, sub(lists, p)?.len())
    } else {
        pos_of(slf, stop)?
    };
    let result = start_list.get_slice(si, start_list.len());
    for p in (sp + 1)..stop_pos {
        result.call_method1(intern!(slf.py(), "extend"), (lists.get_item(p)?,))?;
    }
    let last = sub(lists, stop_pos)?;
    result.call_method1(intern!(slf.py(), "extend"), (last.get_slice(0, stop_idx),))?;
    Ok(result)
}

fn get_slice<'py>(slf: &Bound<'py, PyAny>, s: &Bound<'py, PySlice>) -> R<Bound<'py, PyList>> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let len = gi(slf, intern!(py, "_len"))?;
    let ind = slice_indices(s, len)?;
    let (start, stop, step) = (ind.start as i64, ind.stop as i64, ind.step as i64);
    get_slice_i(slf, &lists, start, stop, step, len as i64)
}

fn get_slice_i<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, start: i64, stop: i64, step: i64, len: i64) -> R<Bound<'py, PyList>> {
    if step == 1 && start < stop {
        return get_range(slf, lists, start, stop, len);
    }
    if step == -1 && start > stop {
        let r = get_slice_i(slf, lists, stop + 1, start + 1, 1, len)?;
        r.reverse()?;
        return Ok(r);
    }
    let out = PyList::empty(slf.py());
    let mut i = start;
    while (step > 0 && i < stop) || (step < 0 && i > stop) {
        out.append(get_i_checked(slf, lists, i, len)?)?;
        i = i.saturating_add(step);
    }
    Ok(out)
}

fn get_i_checked<'py>(slf: &Bound<'py, PyAny>, lists: &Bound<'py, PyList>, i: i64, len: i64) -> R<Bound<'py, PyAny>> {
    if len == 0 {
        return Err(PyIndexError::new_err("list index out of range"));
    }
    get_i(slf, lists, i)
}

fn sorted_values<'py>(slf: &Bound<'py, PyAny>, iterable: &Bound<'py, PyAny>, keyed: bool) -> R<Bound<'py, PyList>> {
    let py = slf.py();
    let values = PyList::type_object(py).call1((iterable,))?.downcast_into::<PyList>()?;
    sort_list(slf, &values, keyed)?;
    Ok(values)
}

fn sort_list(slf: &Bound<'_, PyAny>, values: &Bound<'_, PyList>, keyed: bool) -> R<()> {
    let py = slf.py();
    if keyed {
        let kw = PyDict::new(py);
        kw.set_item(intern!(py, "key"), ga(slf, intern!(py, "_key"))?)?;
        values.call_method(intern!(py, "sort"), (), Some(&kw))?;
    } else if !sort_exact_ints(values)? {
        values.sort()?;
    }
    Ok(())
}

/// Stable native sort when every element is an exact int that fits in i64.
/// Ints have a total order, so a stable sort gives the same list, object for
/// object, as `list.sort()`. Returns false (list untouched) otherwise.
fn sort_exact_ints(values: &Bound<'_, PyList>) -> R<bool> {
    let n = values.len();
    if n < 32 {
        return Ok(false);
    }
    let mut keys: Vec<i64> = Vec::with_capacity(n);
    for item in values.iter() {
        if !item.is_exact_instance_of::<PyInt>() {
            return Ok(false);
        }
        match item.extract::<i64>() {
            Ok(v) => keys.push(v),
            Err(_) => return Ok(false),
        }
    }
    if keys.windows(2).all(|w| w[0] <= w[1]) {
        return Ok(true);
    }
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by_key(|&i| keys[i]);
    let items: Vec<Bound<'_, PyAny>> = order.iter().map(|&i| values.get_item(i)).collect::<R<_>>()?;
    let sorted = PyList::new(values.py(), items)?;
    values.set_slice(0, n, sorted.as_any())?;
    Ok(true)
}

fn add_value(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>, keyed: bool) -> R<()> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    if keyed {
        let keys = gl(slf, intern!(py, "_keys"))?;
        let key = ga(slf, intern!(py, "_key"))?.call1((value,))?;
        if maxes.len() > 0 {
            let mut pos = bis_right(&maxes, &key)?;
            if pos == maxes.len() {
                pos -= 1;
                sub(&lists, pos)?.append(value)?;
                sub(&keys, pos)?.append(&key)?;
                maxes.set_item(pos, &key)?;
            } else {
                let kp = sub(&keys, pos)?;
                let idx = bis_right(&kp, &key)?;
                sub(&lists, pos)?.insert(idx, value)?;
                kp.insert(idx, &key)?;
            }
            expand_with(slf, &lists, &keys, pos, true)?;
        } else {
            lists.append(PyList::new(py, [value])?)?;
            keys.append(PyList::new(py, [&key])?)?;
            maxes.append(&key)?;
        }
    } else if maxes.len() > 0 {
        let mut pos = bis_right(&maxes, value)?;
        if pos == maxes.len() {
            pos -= 1;
            sub(&lists, pos)?.append(value)?;
            maxes.set_item(pos, value)?;
        } else {
            let lp = sub(&lists, pos)?;
            let idx = bis_right(&lp, value)?;
            lp.insert(idx, value)?;
        }
        expand_with(slf, &lists, &lists, pos, false)?;
    } else {
        lists.append(PyList::new(py, [value])?)?;
        maxes.append(value)?;
    }
    set_len(slf, 1)
}

fn update_values(slf: &Bound<'_, PyAny>, iterable: &Bound<'_, PyAny>, keyed: bool) -> R<()> {
    let py = slf.py();
    let lists = gl(slf, intern!(py, "_lists"))?;
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    let mut values = sorted_values(slf, iterable, keyed)?;
    if maxes.len() > 0 {
        let len = gi(slf, intern!(py, "_len"))?;
        if (values.len() as isize) * 4 >= len {
            lists.append(&values)?;
            values = concat_all(&lists)?;
            sort_list(slf, &values, keyed)?;
            slf.call_method0(intern!(py, "_clear"))?;
        } else {
            for v in values.iter() {
                add_value(slf, &v, keyed)?;
            }
            return Ok(());
        }
    }
    let load = gi(slf, intern!(py, "_load"))?;
    let n = values.len();
    let step = load as usize;
    let mut p = 0usize;
    while p < n {
        lists.append(values.get_slice(p, p + step))?;
        p += step;
    }
    if keyed {
        let keys = gl(slf, intern!(py, "_keys"))?;
        let keyf = ga(slf, intern!(py, "_key"))?;
        for l in lists.iter() {
            let kl = PyList::empty(py);
            for v in l.try_iter()? {
                kl.append(keyf.call1((v?,))?)?;
            }
            keys.append(kl)?;
        }
        for k in keys.iter() {
            maxes.append(nth(k.downcast::<PyList>()?, -1)?)?;
        }
    } else {
        for l in lists.iter() {
            maxes.append(nth(l.downcast::<PyList>()?, -1)?)?;
        }
    }
    slf.setattr(intern!(py, "_len"), n)?;
    clear_list(&gl(slf, intern!(py, "_index"))?)
}

/// Find (pos, idx) of the first entry whose key equals `key` and value equals `value`.
/// Mirrors the scanning loop of the key-list methods. Returns None when not found.
fn key_find(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<Option<(usize, usize)>> {
    let py = slf.py();
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    if maxes.len() == 0 {
        return Ok(None);
    }
    let key = ga(slf, intern!(py, "_key"))?.call1((value,))?;
    let mut pos = bis_left(&maxes, &key)?;
    if pos == maxes.len() {
        return Ok(None);
    }
    let lists = gl(slf, intern!(py, "_lists"))?;
    let keys = gl(slf, intern!(py, "_keys"))?;
    let mut idx = bis_left(&sub(&keys, pos)?, &key)?;
    let len_keys = keys.len();
    let mut len_sublist = sub(&keys, pos)?.len();
    loop {
        if sub(&keys, pos)?.get_item(idx)?.ne(&key)? {
            return Ok(None);
        }
        if eq(&sub(&lists, pos)?.get_item(idx)?, value)? {
            return Ok(Some((pos, idx)));
        }
        idx += 1;
        if idx == len_sublist {
            pos += 1;
            if pos == len_keys {
                return Ok(None);
            }
            len_sublist = sub(&keys, pos)?.len();
            idx = 0;
        }
    }
}

/// Unkeyed lookup: (pos, idx, found) like `__contains__`; None when pos runs off the end.
fn plain_find(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<Option<(usize, usize, bool)>> {
    let py = slf.py();
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    if maxes.len() == 0 {
        return Ok(None);
    }
    let pos = bis_left(&maxes, value)?;
    if pos == maxes.len() {
        return Ok(None);
    }
    let lp = sub(&gl(slf, intern!(py, "_lists"))?, pos)?;
    let idx = bis_left(&lp, value)?;
    let found = eq(&lp.get_item(idx)?, value)?;
    Ok(Some((pos, idx, found)))
}

fn not_in(value: &Bound<'_, PyAny>, is: bool) -> R<PyErr> {
    let r = value.repr()?;
    Ok(PyValueError::new_err(if is {
        format!("{} is not in list", r)
    } else {
        format!("{} not in list", r)
    }))
}

fn islice_lists<'py>(lists: &Bound<'py, PyList>, min_pos: usize, min_idx: usize, max_pos: usize, max_idx: usize, reverse: bool) -> R<Bound<'py, PyAny>> {
    let py = lists.py();
    let out = PyList::empty(py);
    if min_pos < max_pos || (min_pos == max_pos && min_idx < max_idx) {
        if min_pos == max_pos {
            let l = sub(lists, min_pos)?;
            out.call_method1(intern!(py, "extend"), (l.get_slice(min_idx, max_idx),))?;
        } else {
            let l = sub(lists, min_pos)?;
            out.call_method1(intern!(py, "extend"), (l.get_slice(min_idx, l.len()),))?;
            for p in (min_pos + 1)..max_pos {
                out.call_method1(intern!(py, "extend"), (lists.get_item(p)?,))?;
            }
            let l = sub(lists, max_pos)?;
            out.call_method1(intern!(py, "extend"), (l.get_slice(0, max_idx),))?;
        }
        if reverse {
            out.reverse()?;
        }
    }
    Ok(PyIterator::from_object(&out)?.into_any())
}

fn empty_iter(py: Python<'_>) -> R<Bound<'_, PyAny>> {
    Ok(PyIterator::from_object(&PyTuple::empty(py))?.into_any())
}

fn irange_impl<'py>(slf: &Bound<'py, PyAny>, ord: &Bound<'py, PyList>, minimum: &Bound<'py, PyAny>, maximum: &Bound<'py, PyAny>, inclusive: &Bound<'py, PyAny>, reverse: bool) -> R<Bound<'py, PyAny>> {
    let py = slf.py();
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    if maxes.len() == 0 {
        return empty_iter(py);
    }
    let (min_pos, min_idx);
    if minimum.is_none() {
        min_pos = 0;
        min_idx = 0;
    } else if inclusive.get_item(0)?.is_truthy()? {
        min_pos = bis_left(&maxes, minimum)?;
        if min_pos == maxes.len() {
            return empty_iter(py);
        }
        min_idx = bis_left(&sub(ord, min_pos)?, minimum)?;
    } else {
        min_pos = bis_right(&maxes, minimum)?;
        if min_pos == maxes.len() {
            return empty_iter(py);
        }
        min_idx = bis_right(&sub(ord, min_pos)?, minimum)?;
    }
    let (mut max_pos, max_idx);
    if maximum.is_none() {
        max_pos = maxes.len() - 1;
        max_idx = sub(ord, max_pos)?.len();
    } else if inclusive.get_item(1)?.is_truthy()? {
        max_pos = bis_right(&maxes, maximum)?;
        if max_pos == maxes.len() {
            max_pos -= 1;
            max_idx = sub(ord, max_pos)?.len();
        } else {
            max_idx = bis_right(&sub(ord, max_pos)?, maximum)?;
        }
    } else {
        max_pos = bis_left(&maxes, maximum)?;
        if max_pos == maxes.len() {
            max_pos -= 1;
            max_idx = sub(ord, max_pos)?.len();
        } else {
            max_idx = bis_left(&sub(ord, max_pos)?, maximum)?;
        }
    }
    let lists = gl(slf, intern!(py, "_lists"))?;
    islice_lists(&lists, min_pos, min_idx, max_pos, max_idx, reverse)
}

fn bisect_impl(slf: &Bound<'_, PyAny>, ord: &Bound<'_, PyList>, value: &Bound<'_, PyAny>, right: bool) -> R<usize> {
    let py = slf.py();
    let maxes = gl(slf, intern!(py, "_maxes"))?;
    if maxes.len() == 0 {
        return Ok(0);
    }
    let pos = if right { bis_right(&maxes, value)? } else { bis_left(&maxes, value)? };
    if pos == maxes.len() {
        return Ok(gi(slf, intern!(py, "_len"))? as usize);
    }
    let sl = sub(ord, pos)?;
    let idx = if right { bis_right(&sl, value)? } else { bis_left(&sl, value)? };
    loc(slf, pos, idx)
}

fn norm_bounds(len: i64, start: &Bound<'_, PyAny>, stop: &Bound<'_, PyAny>) -> R<(i64, i64)> {
    let mut start = if start.is_none() { 0 } else { to_idx(start)?.map_or_else(|| start.extract::<i64>(), Ok)? };
    if start < 0 {
        start += len;
    }
    if start < 0 {
        start = 0;
    }
    let mut stop = if stop.is_none() { len } else { to_idx(stop)?.map_or_else(|| stop.extract::<i64>(), Ok)? };
    if stop < 0 {
        stop += len;
    }
    if stop > len {
        stop = len;
    }
    Ok((start, stop))
}

static CLASSES: GILOnceCell<(Py<PyType>, Py<PyType>)> = GILOnceCell::new();

/// Called once by the Python layer with the two list classes.
#[pyfunction]
fn set_list_classes(plain: &Bound<'_, PyType>, keyed: &Bound<'_, PyType>) -> R<()> {
    let _ = CLASSES.set(plain.py(), (plain.clone().unbind(), keyed.clone().unbind()));
    Ok(())
}

#[pyfunction]
fn add(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    add_value(s, value, is_keyed(s))
}

#[pyfunction]
fn update(slf: &Bound<'_, PyAny>, iterable: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    update_values(s, iterable, is_keyed(s))
}

#[pyfunction]
fn _update(slf: &Bound<'_, PyAny>, iterable: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    update_values(s, iterable, is_keyed(s))
}

#[pyfunction]
fn _expand(slf: &Bound<'_, PyAny>, pos: usize) -> R<()> {
    let s = slf;
    expand(s, pos, is_keyed(s))
}

#[pyfunction]
fn _delete(slf: &Bound<'_, PyAny>, pos: usize, idx: usize) -> R<()> {
    let s = slf;
    delete(s, pos, idx, is_keyed(s))
}

#[pyfunction]
fn _build_index(slf: &Bound<'_, PyAny>) -> R<()> {
    build_index(slf)
}

#[pyfunction]
fn _loc(slf: &Bound<'_, PyAny>, pos: usize, idx: usize) -> R<usize> {
    loc(slf, pos, idx)
}

#[pyfunction]
fn _pos(slf: &Bound<'_, PyAny>, idx: i64) -> R<(usize, usize)> {
    pos_of(slf, idx)
}

#[pyfunction]
fn __contains__(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<bool> {
    let s = slf;
    if is_keyed(s) {
        Ok(key_find(s, value)?.is_some())
    } else {
        Ok(matches!(plain_find(s, value)?, Some((_, _, true))))
    }
}

#[pyfunction]
fn discard(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    if is_keyed(s) {
        if let Some((p, i)) = key_find(s, value)? {
            delete(s, p, i, true)?;
        }
    } else if let Some((p, i, true)) = plain_find(s, value)? {
        delete(s, p, i, false)?;
    }
    Ok(())
}

#[pyfunction]
fn remove(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    if is_keyed(s) {
        match key_find(s, value)? {
            Some((p, i)) => delete(s, p, i, true),
            None => Err(not_in(value, false)?),
        }
    } else {
        match plain_find(s, value)? {
            Some((p, i, true)) => delete(s, p, i, false),
            _ => Err(not_in(value, false)?),
        }
    }
}

/// SortedDict.__setitem__: add the key to the sorted list when new, then store.
#[pyfunction]
fn sd_setitem(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<()> {
    let d = slf.downcast::<PyDict>()?;
    if !d.contains(key)? {
        let list = ga(slf, intern!(slf.py(), "_list"))?;
        add_value(&list, key, is_keyed(&list))?;
    }
    d.set_item(key, value)
}

/// SortedDict.pop: remove the key from the sorted list and the dict.
#[pyfunction]
fn sd_pop<'py>(slf: &Bound<'py, PyAny>, key: &Bound<'py, PyAny>, default: &Bound<'py, PyAny>, not_given: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let d = slf.downcast::<PyDict>()?;
    if d.contains(key)? {
        let list = ga(slf, intern!(slf.py(), "_list"))?;
        remove(&list, key)?;
        let v = match d.get_item(key)? {
            Some(v) => v,
            None => return Err(PyKeyError::new_err((key.clone().unbind(),))),
        };
        d.del_item(key)?;
        Ok(v)
    } else if default.is(not_given) {
        Err(PyKeyError::new_err((key.clone().unbind(),)))
    } else {
        Ok(default.clone())
    }
}

#[pyfunction]
fn __delitem__(slf: &Bound<'_, PyAny>, index: &Bound<'_, PyAny>) -> R<()> {
    let s = slf;
    let py = s.py();
    let keyed = is_keyed(s);
    if let Ok(sl) = index.downcast::<PySlice>() {
        let len = gi(s, intern!(py, "_len"))?;
        let ind = slice_indices(sl, len)?;
        let (start, stop, step) = (ind.start as i64, ind.stop as i64, ind.step as i64);
        let len = len as i64;
        if step == 1 && start < stop {
            if start == 0 && stop == len {
                s.call_method0(intern!(py, "_clear"))?;
                return Ok(());
            } else if len <= 8 * (stop - start) {
                let lists = gl(s, intern!(py, "_lists"))?;
                let values = get_slice_i(s, &lists, 0, start, 1, len)?;
                if stop < len {
                    values.call_method1(intern!(py, "extend"), (get_slice_i(s, &lists, stop, len, 1, len)?,))?;
                }
                s.call_method0(intern!(py, "_clear"))?;
                s.call_method1(intern!(py, "_update"), (values,))?;
                return Ok(());
            }
        }
        let mut idxs: Vec<i64> = Vec::new();
        let mut i = start;
        while (step > 0 && i < stop) || (step < 0 && i > stop) {
            idxs.push(i);
            i = i.saturating_add(step);
        }
        if step > 0 {
            idxs.reverse();
        }
        for i in idxs {
            let (p, x) = pos_of(s, i)?;
            delete(s, p, x, keyed)?;
        }
        Ok(())
    } else {
        let i = match to_idx(index)? {
            Some(i) => i,
            None => {
                let lists = gl(s, intern!(py, "_lists"))?;
                let (p, x) = pos_obj(s, &lists, index)?;
                let target = if keyed {
                    let kp = sub(&gl(s, intern!(py, "_keys"))?, p)?;
                    sub(&lists, p)?;
                    kp
                } else {
                    sub(&lists, p)?
                };
                target.as_any().del_item(&x)?;
                return Err(type_err());
            }
        };
        let (p, x) = pos_of(s, i)?;
        delete(s, p, x, keyed)
    }
}

#[pyfunction]
fn __getitem__<'py>(slf: &Bound<'py, PyAny>, index: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    if let Ok(sl) = index.downcast::<PySlice>() {
        Ok(get_slice(s, sl)?.into_any())
    } else {
        get_int(s, index)
    }
}

#[pyfunction]
fn _getitem<'py>(slf: &Bound<'py, PyAny>, index: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    __getitem__(slf, index)
}

#[pyfunction]
fn __setitem__(_slf: &Bound<'_, PyAny>, _index: &Bound<'_, PyAny>, _value: &Bound<'_, PyAny>) -> R<()> {
    Err(PyNotImplementedError::new_err("use ``del sl[index]`` and ``sl.add(value)`` instead"))
}

#[pyfunction]
fn reverse(_slf: &Bound<'_, PyAny>) -> R<()> {
    Err(PyNotImplementedError::new_err("use ``reversed(sl)`` instead"))
}

#[pyfunction]
fn append(_slf: &Bound<'_, PyAny>, _value: &Bound<'_, PyAny>) -> R<()> {
    Err(PyNotImplementedError::new_err("use ``sl.add(value)`` instead"))
}

#[pyfunction]
fn extend(_slf: &Bound<'_, PyAny>, _values: &Bound<'_, PyAny>) -> R<()> {
    Err(PyNotImplementedError::new_err("use ``sl.update(values)`` instead"))
}

#[pyfunction]
fn insert(_slf: &Bound<'_, PyAny>, _index: &Bound<'_, PyAny>, _value: &Bound<'_, PyAny>) -> R<()> {
    Err(PyNotImplementedError::new_err("use ``sl.add(value)`` instead"))
}

#[pyfunction]
#[pyo3(signature = (slf, start=None, stop=None, reverse=None))]
fn islice<'py>(slf: &Bound<'py, PyAny>, start: Option<&Bound<'py, PyAny>>, stop: Option<&Bound<'py, PyAny>>, reverse: Option<&Bound<'py, PyAny>>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let py = s.py();
    let len = gi(s, intern!(py, "_len"))?;
    if len == 0 {
        return empty_iter(py);
    }
    let none = py.None().into_bound(py);
    let st = start.unwrap_or(&none);
    let sp = stop.unwrap_or(&none);
    let sl = PySlice::type_object(py).call1((st, sp))?.downcast_into::<PySlice>()?;
    let ind = slice_indices(&sl, len)?;
    let (start, stop) = (ind.start as i64, ind.stop as i64);
    if start >= stop {
        return empty_iter(py);
    }
    let (min_pos, min_idx) = pos_of(s, start)?;
    let lists = gl(s, intern!(py, "_lists"))?;
    let (max_pos, max_idx) = if stop == len as i64 {
        (lists.len() - 1, nth_sub(&lists, -1)?.len())
    } else {
        pos_of(s, stop)?
    };
    islice_lists(&lists, min_pos, min_idx, max_pos, max_idx, truthy(reverse)?)
}

#[pyfunction]
fn _islice<'py>(slf: &Bound<'py, PyAny>, min_pos: usize, min_idx: usize, max_pos: usize, max_idx: usize, reverse: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let lists = gl(s, intern!(s.py(), "_lists"))?;
    islice_lists(&lists, min_pos, min_idx, max_pos, max_idx, reverse.is_truthy()?)
}

#[pyfunction]
#[pyo3(signature = (slf, minimum, maximum, inclusive, reverse=None))]
fn irange<'py>(slf: &Bound<'py, PyAny>, minimum: Option<&Bound<'py, PyAny>>, maximum: Option<&Bound<'py, PyAny>>, inclusive: &Bound<'py, PyAny>, reverse: Option<&Bound<'py, PyAny>>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let py = s.py();
    let none = py.None().into_bound(py);
    let mut minimum = minimum.unwrap_or(&none).clone();
    let mut maximum = maximum.unwrap_or(&none).clone();
    let keyed = is_keyed(s);
    if keyed {
        let keyf = ga(s, intern!(py, "_key"))?;
        if !minimum.is_none() {
            minimum = keyf.call1((&minimum,))?;
        }
        if !maximum.is_none() {
            maximum = keyf.call1((&maximum,))?;
        }
    }
    let ord = order_list(s, keyed)?;
    irange_impl(s, &ord, &minimum, &maximum, inclusive, truthy(reverse)?)
}

#[pyfunction]
fn bisect_left(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<usize> {
    let s = slf;
    let keyed = is_keyed(s);
    let ord = order_list(s, keyed)?;
    if keyed {
        let k = ga(s, intern!(s.py(), "_key"))?.call1((value,))?;
        return bisect_impl(s, &ord, &k, false);
    }
    bisect_impl(s, &ord, value, false)
}

#[pyfunction]
fn bisect_right(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<usize> {
    let s = slf;
    let keyed = is_keyed(s);
    let ord = order_list(s, keyed)?;
    if keyed {
        let k = ga(s, intern!(s.py(), "_key"))?.call1((value,))?;
        return bisect_impl(s, &ord, &k, true);
    }
    bisect_impl(s, &ord, value, true)
}

#[pyfunction]
fn bisect(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<usize> {
    bisect_right(slf, value)
}

#[pyfunction]
fn _bisect_right(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<usize> {
    bisect_right(slf, value)
}

#[pyfunction]
fn count(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>) -> R<isize> {
    let s = slf;
    let py = s.py();
    let maxes = gl(s, intern!(py, "_maxes"))?;
    if maxes.len() == 0 {
        return Ok(0);
    }
    if is_keyed(s) {
        let key = ga(s, intern!(py, "_key"))?.call1((value,))?;
        let mut pos = bis_left(&maxes, &key)?;
        if pos == maxes.len() {
            return Ok(0);
        }
        let lists = gl(s, intern!(py, "_lists"))?;
        let keys = gl(s, intern!(py, "_keys"))?;
        let mut idx = bis_left(&sub(&keys, pos)?, &key)?;
        let mut total = 0isize;
        let len_keys = keys.len();
        let mut len_sublist = sub(&keys, pos)?.len();
        loop {
            if sub(&keys, pos)?.get_item(idx)?.ne(&key)? {
                return Ok(total);
            }
            if eq(&sub(&lists, pos)?.get_item(idx)?, value)? {
                total += 1;
            }
            idx += 1;
            if idx == len_sublist {
                pos += 1;
                if pos == len_keys {
                    return Ok(total);
                }
                len_sublist = sub(&keys, pos)?.len();
                idx = 0;
            }
        }
    }
    let pos_left = bis_left(&maxes, value)?;
    if pos_left == maxes.len() {
        return Ok(0);
    }
    let lists = gl(s, intern!(py, "_lists"))?;
    let idx_left = bis_left(&sub(&lists, pos_left)?, value)?;
    let pos_right = bis_right(&maxes, value)?;
    if pos_right == maxes.len() {
        let len = gi(s, intern!(py, "_len"))?;
        return Ok(len - loc(s, pos_left, idx_left)? as isize);
    }
    let idx_right = bis_right(&sub(&lists, pos_right)?, value)?;
    if pos_left == pos_right {
        return Ok(idx_right as isize - idx_left as isize);
    }
    let right = loc(s, pos_right, idx_right)?;
    let left = loc(s, pos_left, idx_left)?;
    Ok(right as isize - left as isize)
}

#[pyfunction]
fn copy<'py>(slf: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let cls = s.get_type();
    if is_keyed(s) {
        let kw = PyDict::new(s.py());
        kw.set_item(intern!(s.py(), "key"), ga(s, intern!(s.py(), "_key"))?)?;
        cls.call((s,), Some(&kw))
    } else {
        cls.call1((s,))
    }
}

#[pyfunction]
fn __copy__<'py>(slf: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    copy(slf)
}

#[pyfunction]
fn pop<'py>(slf: &Bound<'py, PyAny>, index: &Bound<'py, PyAny>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let py = s.py();
    let keyed = is_keyed(s);
    if gi(s, intern!(py, "_len"))? == 0 {
        return Err(PyIndexError::new_err("pop index out of range"));
    }
    let lists = gl(s, intern!(py, "_lists"))?;
    let index = match to_idx(index)? {
        Some(i) => i,
        None => match eq_zero_or_last(index)? {
            Some(i) => i,
            None => {
                let (p, x) = getpop_obj(s, &lists, index)?;
                let val = sub(&lists, p)?.as_any().get_item(&x)?;
                delete(s, p, x.extract::<usize>()?, keyed)?;
                return Ok(val);
            }
        },
    };
    if index == 0 {
        let val = nth(&nth_sub(&lists, 0)?, 0)?;
        delete(s, 0, 0, keyed)?;
        return Ok(val);
    }
    if index == -1 {
        let pos = lists.len() - 1;
        let lp = sub(&lists, pos)?;
        let loc_ = lp.len() as isize - 1;
        let val = nth(&lp, loc_)?;
        delete(s, pos, loc_ as usize, keyed)?;
        return Ok(val);
    }
    let first = nth_sub(&lists, 0)?;
    if 0 <= index && index < first.len() as i64 {
        let val = first.get_item(index as usize)?;
        delete(s, 0, index as usize, keyed)?;
        return Ok(val);
    }
    let len_last = nth_sub(&lists, -1)?.len() as i64;
    if -len_last < index && index < 0 {
        let pos = lists.len() - 1;
        let l = (len_last + index) as usize;
        let val = sub(&lists, pos)?.get_item(l)?;
        delete(s, pos, l, keyed)?;
        return Ok(val);
    }
    let (pos, idx) = pos_of(s, index)?;
    let val = sub(&lists, pos)?.get_item(idx)?;
    delete(s, pos, idx, keyed)?;
    Ok(val)
}

#[pyfunction]
#[pyo3(signature = (slf, value, start=None, stop=None))]
fn index(slf: &Bound<'_, PyAny>, value: &Bound<'_, PyAny>, start: Option<&Bound<'_, PyAny>>, stop: Option<&Bound<'_, PyAny>>) -> R<usize> {
    let s = slf;
    let py = s.py();
    let len = gi(s, intern!(py, "_len"))? as i64;
    if len == 0 {
        return Err(not_in(value, true)?);
    }
    let none = py.None().into_bound(py);
    let (start, stop) = norm_bounds(len, start.unwrap_or(&none), stop.unwrap_or(&none))?;
    if stop <= start {
        return Err(not_in(value, true)?);
    }
    let maxes = gl(s, intern!(py, "_maxes"))?;
    let lists = gl(s, intern!(py, "_lists"))?;
    if is_keyed(s) {
        let key = ga(s, intern!(py, "_key"))?.call1((value,))?;
        let mut pos = bis_left(&maxes, &key)?;
        if pos == maxes.len() {
            return Err(not_in(value, true)?);
        }
        let stop = stop - 1;
        let keys = gl(s, intern!(py, "_keys"))?;
        let mut idx = bis_left(&sub(&keys, pos)?, &key)?;
        let len_keys = keys.len();
        let mut len_sublist = sub(&keys, pos)?.len();
        loop {
            if sub(&keys, pos)?.get_item(idx)?.ne(&key)? {
                return Err(not_in(value, true)?);
            }
            if eq(&sub(&lists, pos)?.get_item(idx)?, value)? {
                let l = loc(s, pos, idx)? as i64;
                if start <= l && l <= stop {
                    return Ok(l as usize);
                } else if l > stop {
                    break;
                }
            }
            idx += 1;
            if idx == len_sublist {
                pos += 1;
                if pos == len_keys {
                    return Err(not_in(value, true)?);
                }
                len_sublist = sub(&keys, pos)?.len();
                idx = 0;
            }
        }
        return Err(not_in(value, true)?);
    }
    let pos_left = bis_left(&maxes, value)?;
    if pos_left == maxes.len() {
        return Err(not_in(value, true)?);
    }
    let lp = sub(&lists, pos_left)?;
    let idx_left = bis_left(&lp, value)?;
    if lp.get_item(idx_left)?.ne(value)? {
        return Err(not_in(value, true)?);
    }
    let stop = stop - 1;
    let left = loc(s, pos_left, idx_left)? as i64;
    if start <= left {
        if left <= stop {
            return Ok(left as usize);
        }
    } else {
        let right = s.call_method1(intern!(py, "_bisect_right"), (value,))?.extract::<i64>()? - 1;
        if start <= right {
            return Ok(start as usize);
        }
    }
    Err(not_in(value, true)?)
}

#[pyfunction]
#[pyo3(signature = (slf, min_key, max_key, inclusive, reverse=None))]
fn irange_key<'py>(slf: &Bound<'py, PyAny>, min_key: Option<&Bound<'py, PyAny>>, max_key: Option<&Bound<'py, PyAny>>, inclusive: &Bound<'py, PyAny>, reverse: Option<&Bound<'py, PyAny>>) -> R<Bound<'py, PyAny>> {
    let s = slf;
    let py = s.py();
    let none = py.None().into_bound(py);
    let ord = gl(s, intern!(py, "_keys"))?;
    irange_impl(s, &ord, min_key.unwrap_or(&none), max_key.unwrap_or(&none), inclusive, truthy(reverse)?)
}

#[pyfunction]
#[pyo3(signature = (slf, min_key, max_key, inclusive, reverse=None))]
fn _irange_key<'py>(slf: &Bound<'py, PyAny>, min_key: Option<&Bound<'py, PyAny>>, max_key: Option<&Bound<'py, PyAny>>, inclusive: &Bound<'py, PyAny>, reverse: Option<&Bound<'py, PyAny>>) -> R<Bound<'py, PyAny>> {
    irange_key(slf, min_key, max_key, inclusive, reverse)
}

#[pyfunction]
fn bisect_key_left(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>) -> R<usize> {
    let s = slf;
    bisect_impl(s, &gl(s, intern!(s.py(), "_keys"))?, key, false)
}

#[pyfunction]
fn _bisect_key_left(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>) -> R<usize> {
    bisect_key_left(slf, key)
}

#[pyfunction]
fn bisect_key_right(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>) -> R<usize> {
    let s = slf;
    bisect_impl(s, &gl(s, intern!(s.py(), "_keys"))?, key, true)
}

#[pyfunction]
fn _bisect_key_right(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>) -> R<usize> {
    bisect_key_right(slf, key)
}

#[pyfunction]
fn bisect_key(slf: &Bound<'_, PyAny>, key: &Bound<'_, PyAny>) -> R<usize> {
    bisect_key_right(slf, key)
}

#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(add, m)?)?;
    m.add_function(wrap_pyfunction!(update, m)?)?;
    m.add_function(wrap_pyfunction!(_update, m)?)?;
    m.add_function(wrap_pyfunction!(_expand, m)?)?;
    m.add_function(wrap_pyfunction!(_delete, m)?)?;
    m.add_function(wrap_pyfunction!(_build_index, m)?)?;
    m.add_function(wrap_pyfunction!(_loc, m)?)?;
    m.add_function(wrap_pyfunction!(_pos, m)?)?;
    m.add_function(wrap_pyfunction!(__contains__, m)?)?;
    m.add_function(wrap_pyfunction!(discard, m)?)?;
    m.add_function(wrap_pyfunction!(remove, m)?)?;
    m.add_function(wrap_pyfunction!(__delitem__, m)?)?;
    m.add_function(wrap_pyfunction!(__getitem__, m)?)?;
    m.add_function(wrap_pyfunction!(_getitem, m)?)?;
    m.add_function(wrap_pyfunction!(__setitem__, m)?)?;
    m.add_function(wrap_pyfunction!(reverse, m)?)?;
    m.add_function(wrap_pyfunction!(append, m)?)?;
    m.add_function(wrap_pyfunction!(extend, m)?)?;
    m.add_function(wrap_pyfunction!(insert, m)?)?;
    m.add_function(wrap_pyfunction!(islice, m)?)?;
    m.add_function(wrap_pyfunction!(_islice, m)?)?;
    m.add_function(wrap_pyfunction!(irange, m)?)?;
    m.add_function(wrap_pyfunction!(bisect_left, m)?)?;
    m.add_function(wrap_pyfunction!(bisect_right, m)?)?;
    m.add_function(wrap_pyfunction!(bisect, m)?)?;
    m.add_function(wrap_pyfunction!(_bisect_right, m)?)?;
    m.add_function(wrap_pyfunction!(count, m)?)?;
    m.add_function(wrap_pyfunction!(copy, m)?)?;
    m.add_function(wrap_pyfunction!(__copy__, m)?)?;
    m.add_function(wrap_pyfunction!(pop, m)?)?;
    m.add_function(wrap_pyfunction!(index, m)?)?;
    m.add_function(wrap_pyfunction!(irange_key, m)?)?;
    m.add_function(wrap_pyfunction!(_irange_key, m)?)?;
    m.add_function(wrap_pyfunction!(bisect_key_left, m)?)?;
    m.add_function(wrap_pyfunction!(_bisect_key_left, m)?)?;
    m.add_function(wrap_pyfunction!(bisect_key_right, m)?)?;
    m.add_function(wrap_pyfunction!(_bisect_key_right, m)?)?;
    m.add_function(wrap_pyfunction!(bisect_key, m)?)?;
    m.add_function(wrap_pyfunction!(set_list_classes, m)?)?;
    m.add_function(wrap_pyfunction!(sd_setitem, m)?)?;
    m.add_function(wrap_pyfunction!(sd_pop, m)?)?;
    Ok(())
}

fn pint(py: Python<'_>, v: i64) -> R<Bound<'_, PyAny>> {
    Ok(v.into_pyobject(py)?.into_any())
}
