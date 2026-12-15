import os
from functools import lru_cache

from neo4j import GraphDatabase
from sklearn.feature_extraction.text import TfidfVectorizer

from backend.topology import DEPENDENCIES, traverse

DOCUMENTS = {
    "cpu": ("api", "runbook", "CPU overload", "Compare CPU and request rate. Inspect expensive API handlers and review capacity."),
    "memory": ("redis", "runbook", "Memory leak", "Compare baseline memory and eviction counters. Inspect retention and key expirations."),
    "db": ("postgres", "runbook", "DB connection delay", "Inspect connection pool wait time and slow queries. Compare PostgreSQL latency."),
    "errors": ("api", "runbook", "API error surge", "Group 5xx errors by endpoint and correlate upstream timeouts."),
    "traffic": ("frontend", "runbook", "Traffic spike", "Compare request volume, latency and error rate before proposing rate limiting."),
    "compound": ("ai", "incident", "Compound degradation", "In simulation, CPU pressure and downstream timeouts coincided. Check LLM latency and Redis memory."),
    "gradual": ("llm", "incident", "Gradual latency", "Historical simulation showed latency growing over an hour. Compare recent percentiles with baseline."),
    "db-log": ("postgres", "log", "Historical PostgreSQL log", "Synthetic sample: connection acquisition exceeded its latency budget."),
}
EVIDENCE_SCENARIO = {
    "cpu": "cpu_overload", "memory": "memory_leak", "db": "db_delay", "db-log": "db_delay",
    "errors": "api_errors", "traffic": "traffic_spike", "compound": "compound", "gradual": "gradual",
}

KOREAN_DOCUMENTS = {
    "cpu": ("CPU 과부하", "CPU 사용률과 요청률을 비교하세요. 처리 비용이 큰 API 핸들러와 처리 용량을 점검하세요."),
    "memory": ("메모리 누수", "기준 메모리 사용량과 키 제거 건수를 비교하세요. 데이터 보관 정책과 키 만료 설정을 점검하세요."),
    "db": ("DB 연결 지연", "연결 풀 대기 시간과 느린 쿼리를 확인하세요. PostgreSQL의 응답 지연을 비교하세요."),
    "errors": ("API 오류 급증", "엔드포인트별 5xx 오류를 모아 상위 서비스의 시간 초과와 발생 시점을 비교하세요."),
    "traffic": ("트래픽 급증", "요청 제한을 검토하기 전에 요청량, 지연 시간 및 오류율을 비교하세요."),
    "compound": ("복합 성능 저하", "시뮬레이션에서 CPU 부하와 의존 서비스의 시간 초과가 동시에 발생했습니다. LLM 지연과 Redis 메모리를 확인하세요."),
    "gradual": ("점진적 응답 지연", "과거 시뮬레이션에서 한 시간 동안 지연이 증가했습니다. 최근 백분위수를 기준값과 비교하세요."),
    "db-log": ("이전 PostgreSQL 로그", "합성 로그에 따르면 연결을 얻는 데 허용 지연 시간을 초과했습니다."),
}


def evidence_for_language(evidence, language):
    def localize(document):
        translation = KOREAN_DOCUMENTS.get(document["id"])
        if translation is None:
            return document
        title, description = translation
        return {**document, "title": title, "text": description}

    return [localize(document) for document in evidence] if language == "ko" else evidence

GRAPH_QUERY = """
MATCH path=(s:Service {id:$source})-[:DEPENDS_ON*0..5]->(target:Service)
WHERE length(path) <= $depth
WITH target, min(length(path)) AS hops
MATCH (target)-[:HAS_EVIDENCE]->(doc:Evidence)
RETURN doc.id AS id, hops ORDER BY id
"""


@lru_cache(maxsize=1)
def graph_driver():
    uri = os.getenv("NEO4J_URI")
    if not uri:
        return None
    return GraphDatabase.driver(uri, auth=(os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
                                connection_timeout=3, connection_acquisition_timeout=5)


@lru_cache(maxsize=1)
def vector_index():
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
    matrix = vectorizer.fit_transform([" ".join(row) for row in DOCUMENTS.values()])
    return vectorizer, matrix


def search(query, source=None, mode="hybrid", limit=4):
    vectorizer, matrix = vector_index()
    similarities = (matrix @ vectorizer.transform([query]).T).toarray().ravel()
    vector_rank = [doc for doc, value in sorted(zip(DOCUMENTS, similarities), key=lambda pair: -pair[1]) if value > 0]
    driver = graph_driver() if mode != "vector" and source else None
    graph_distances = {}
    if driver:
        from neo4j import Query

        with driver.session(database=os.getenv("NEO4J_DATABASE") or None) as session:
            records = session.run(Query(GRAPH_QUERY, timeout=4), source=source, depth=5)
            graph_distances = {record["id"]: record["hops"] for record in records if record["id"] in DOCUMENTS}
    elif mode != "vector" and source:
        distances = {source: 0, **traverse(DEPENDENCIES, source, 5)}
        graph_distances = {doc: distances[row[0]] for doc, row in DOCUMENTS.items() if row[0] in distances}
    graph_rank = sorted(graph_distances, key=lambda doc: (
        graph_distances[doc], -similarities[list(DOCUMENTS).index(doc)], doc,
    ))
    if mode == "vector":
        ranked = vector_rank
    elif mode == "graph":
        ranked = graph_rank
    else:
        scores = {}
        for ranking in (vector_rank, graph_rank):
            for index, doc in enumerate(ranking, 1):
                scores[doc] = scores.get(doc, 0) + 1 / (60 + index)
        ranked = sorted(scores, key=lambda doc: (-scores[doc], doc))
    return {
        "mode": mode,
        "graph_backend": ("neo4j" if driver else "in-memory") if mode != "vector" and source else None,
        "evidence": [
            dict(zip(("service", "kind", "title", "text"), DOCUMENTS[doc]), id=doc,
                 graph_hops=graph_distances.get(doc))
            for doc in ranked[:limit]
        ],
    }


def seed_neo4j():
    driver = graph_driver()
    if driver is None:
        raise RuntimeError("Set NEO4J_URI and NEO4J_PASSWORD to seed Neo4j.")
    def execute(statement, **parameters):
        return driver.execute_query(statement, parameters_=parameters, database_=os.getenv("NEO4J_DATABASE") or None)

    execute("CREATE CONSTRAINT service_id IF NOT EXISTS FOR (n:Service) REQUIRE n.id IS UNIQUE")
    execute("CREATE CONSTRAINT evidence_id IF NOT EXISTS FOR (n:Evidence) REQUIRE n.id IS UNIQUE")
    execute("CREATE CONSTRAINT opsgraph_scenario_id IF NOT EXISTS FOR (n:Scenario) REQUIRE n.id IS UNIQUE")
    execute(
        "UNWIND $edges AS edge MERGE (s:Service {id:edge[0]}) MERGE (t:Service {id:edge[1]}) "
        "MERGE (s)-[:DEPENDS_ON]->(t)", edges=DEPENDENCIES,
    )
    execute(
        "UNWIND $docs AS doc MATCH (s:Service {id:doc.service}) "
        "MERGE (e:Evidence {id:doc.id}) SET e += doc MERGE (s)-[:HAS_EVIDENCE]->(e)",
        docs=[dict(zip(("service", "kind", "title", "text"), row), id=key) for key, row in DOCUMENTS.items()],
    )
    execute(
        "UNWIND $links AS link MATCH (doc:Evidence {id:link[0]}) "
        "MERGE (scenario:Scenario {id:link[1]}) MERGE (doc)-[:DESCRIBES]->(scenario)",
        links=list(EVIDENCE_SCENARIO.items()),
    )


if __name__ == "__main__":
    from dotenv import load_dotenv

    load_dotenv()
    seed_neo4j()
