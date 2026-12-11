"""Checks that the query helpers pass uid values to Neo4j as query parameters.

These tests use a mock Neo4j session, so they need no database. They are not in
queries/tests/ because the conftest.py there needs the full app config. If the
app config (and so the resources package) is not available, stand-ins are used
so that the query modules can be imported.
"""
import sys
import types
from unittest import mock

import pytest

try:
    from resources.neo4j import Neo4j
except Exception:
    class Neo4j:
        get_db = None

    for name, attrs in [
        ('resources', {'__path__': []}),
        ('resources.globals', {'Globals': object}),
        ('resources.neo4j', {'Neo4j': Neo4j}),
    ]:
        sys.modules[name] = types.ModuleType(name)
        vars(sys.modules[name]).update(attrs)

from queries import cql_queries
from queries.gwas_info_node import GwasInfo
from queries.unique_node import UniqueNode
from queries.unique_rel import UniqueRel

# Values with a quote in them. The second one would change the query if it was part of the query text.
UIDS = ["o'neil@example.org", "x'}) RETURN 1 AS n //"]


@pytest.fixture
def tx():
    with mock.patch.object(Neo4j, 'get_db') as get_db:
        yield get_db.return_value


@pytest.mark.parametrize('uid', UIDS)
def test_get_groups_for_user(tx, uid):
    tx.run.return_value = [{'name': 'developer'}]

    assert cql_queries.get_groups_for_user(uid) == {'public', 'developer'}

    tx.run.assert_called_once_with(
        "MATCH (:User {uid:$uid})-[:MEMBER_OF]->(g:Group) RETURN g.name as name;",
        uid=uid
    )


@pytest.mark.parametrize('uid', UIDS)
def test_get_node(tx, uid):
    tx.run.return_value.single.return_value = {'n': {'uid': uid, 'propone': 'a', 'proptwo': 'b'}}

    assert UniqueNode.get_node(uid) == {'uid': uid, 'propone': 'a', 'proptwo': 'b'}

    tx.run.assert_called_once_with("MATCH (n:UniqueNode {uid: $uid}) RETURN n;", uid=uid)


@pytest.mark.parametrize('uid', UIDS)
def test_get_node_of_subclass(tx, uid):
    tx.run.return_value.single.return_value = None

    with pytest.raises(LookupError):
        GwasInfo.get_node(uid)

    tx.run.assert_called_once_with("MATCH (n:GwasInfo {id: $uid}) RETURN n;", uid=uid)


@pytest.mark.parametrize('uid', UIDS)
def test_create_rel(tx, uid):
    rel = UniqueRel(test_prop1='a', test_prop2='b')

    rel.create_rel(UniqueNode(uid=uid), GwasInfo(id='ieu-a-2'))
    rel.create_rel(GwasInfo(id='ieu-a-2'), UniqueNode(uid=uid))

    assert tx.run.call_args_list == [
        mock.call(
            "MATCH (l:UniqueNode {uid:$lhs_uid}) MATCH (r:GwasInfo {id:$rhs_uid}) "
            "MERGE (l)-[rel:UNIQUE_REL]->(r) SET rel = $rel_props;",
            lhs_uid=uid, rhs_uid='ieu-a-2', rel_props=rel
        ),
        mock.call(
            "MATCH (l:GwasInfo {id:$lhs_uid}) MATCH (r:UniqueNode {uid:$rhs_uid}) "
            "MERGE (l)-[rel:UNIQUE_REL]->(r) SET rel = $rel_props;",
            lhs_uid='ieu-a-2', rhs_uid=uid, rel_props=rel
        ),
    ]
