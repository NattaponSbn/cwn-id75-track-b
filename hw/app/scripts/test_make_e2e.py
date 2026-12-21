import make_e2e as m

G = m.parse_groups('8101-8104,8201-8204')


def rows(n, up=('127.0.0.1:8101', '127.0.0.1:8201')):
    return [dict(filename=f'f{i}.jpg', requestId=f'r{i}', upstream=up[i % 2], status='OK', seq=str(i + 1)) for i in range(n)]


def log(n, miss=()):
    return {f'r{i}': dict(upstream='127.0.0.1:8101') for i in range(n) if i not in miss}


def test_ok_both_groups():
    doc, ok = m.build(rows(10), log(10), G)
    assert ok and 'MISSING' not in doc


def test_missing_request_id_in_log_fails():
    assert not m.build(rows(10), log(10, miss=(3,)), G)[1]


def test_single_group_fails():
    assert not m.build(rows(10, up=('127.0.0.1:8101',) * 2), log(10), G)[1]


def test_failover_uses_last_hop():
    assert m.group_of('127.0.0.1:8201, 127.0.0.1:8101', G) == '8101-8104'
