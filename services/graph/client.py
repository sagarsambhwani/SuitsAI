import logging
from typing import List, Dict, Any, Optional
from services.api.config import get_settings
from services.graph.ontology import GraphNode, GraphRelationship, RegulatoryImpactPath

logger = logging.getLogger(__name__)
settings = get_settings()


class Neo4jClient:
    """Client for executing Cypher queries with edge provenance and tenant scoping."""

    def __init__(self):
        self._driver = None

    def connect(self):
        from neo4j import GraphDatabase
        self._driver = GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        self._driver.verify_connectivity()
        logger.info("Connected successfully to Neo4j database")

    def close(self):
        if self._driver:
            self._driver.close()

    def sync_node(self, node: GraphNode):
        with self._driver.session(database=settings.NEO4J_DATABASE) as session:
            props_cypher = ", ".join([f"n.{k} = ${k}" for k in node.properties.keys()])
            query = f"MERGE (n:{node.label} {{id: $id}}) SET {props_cypher}"
            params = {"id": node.id, **node.properties}
            session.run(query, params)

    def sync_relationship(self, rel: GraphRelationship):
        with self._driver.session(database=settings.NEO4J_DATABASE) as session:
            query = f"""
            MATCH (a {{id: $source_id}}), (b {{id: $target_id}})
            MERGE (a)-[r:{rel.rel_type}]->(b)
            SET r += $props,
                r.source_evidence_id = $source_evidence_id,
                r.extraction_run_id = $extraction_run_id,
                r.method = $method,
                r.confidence = $confidence,
                r.reviewer_status = $reviewer_status
            """
            session.run(
                query,
                source_id=rel.source_id,
                target_id=rel.target_id,
                props=rel.properties,
                source_evidence_id=rel.source_evidence_id,
                extraction_run_id=rel.extraction_run_id,
                method=rel.method,
                confidence=rel.confidence,
                reviewer_status=rel.reviewer_status,
            )

    def get_impact_paths(self, regulation_id: str, tenant_id: str) -> List[RegulatoryImpactPath]:
        """Traverse the knowledge graph from a regulation to affected tenant policies and controls."""
        with self._driver.session(database=settings.NEO4J_DATABASE) as session:
            cypher = """
            MATCH (reg:Regulation {id: $regulation_id})-[:HAS_SECTION*0..1]->(sec)-[:CONTAINS|REQUIRES*1..1]->(req:Requirement)
            MATCH (req)-[r:AFFECTS]->(pol:Policy {tenant_id: $tenant_id})
            OPTIONAL MATCH (pol)-[:CONTAINS]->(clause:PolicyClause)
            OPTIONAL MATCH (req)-[:IMPLEMENTED_BY]->(ctl:Control {tenant_id: $tenant_id})
            RETURN reg.id AS reg_id, reg.code AS reg_code,
                   req.id AS req_id, req.req_code AS req_code, req.obligation_text AS obligation_text,
                   pol.id AS pol_id, pol.policy_code AS pol_code, pol.title AS pol_title, pol.owner_department AS bu,
                   clause.id AS clause_id, clause.clause_number AS clause_num,
                   ctl.id AS ctl_id, ctl.control_code AS ctl_code,
                   r.source_evidence_id AS evidence_id, r.reviewer_status AS rev_status
            """
            result = session.run(cypher, regulation_id=regulation_id, tenant_id=tenant_id)
            paths = []
            for record in result:
                paths.append(
                    RegulatoryImpactPath(
                        regulation_id=record["reg_id"],
                        regulation_code=record["reg_code"],
                        requirement_id=record["req_id"],
                        requirement_code=record["req_code"],
                        obligation_text=record["obligation_text"],
                        policy_id=record["pol_id"],
                        policy_code=record["pol_code"],
                        policy_title=record["pol_title"],
                        clause_id=record["clause_id"],
                        clause_number=record["clause_num"],
                        control_id=record["ctl_id"],
                        control_code=record["ctl_code"],
                        business_unit=record["bu"],
                        source_evidence_id=record["evidence_id"],
                        provenance_status=record["rev_status"] or "UNKNOWN",
                        path_nodes=[record["reg_code"], record["req_code"], record["pol_code"]],
                    )
                )
            return paths

    find_impact_paths = get_impact_paths


_graph_client = None


def get_graph_client() -> Neo4jClient:
    global _graph_client
    if _graph_client is None:
        client = Neo4jClient()
        client.connect()
        _graph_client = client
    return _graph_client
