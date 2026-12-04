SECTION 1.10: GRAPH MODEL VERIFICATION

This folder holds the evidence for Section 1.10 of the report:
- task12.cypher: the final Task 12 query (same as queries/neo4j_queries.cypher).
- figures/: the graph model diagram and the Task 12 screenshot from Neo4j Browser.
- evidence/: loader output, node and relationship counts, and the check of the
  Task 12 result against the generated CSV files.

HOW TO RERUN
Run from the repository root with Python 3.10+:

python -m pip install -r requirements.txt
python generator/generate_data.py --out data-section110 --seed 42

Start a separate Neo4j container so the main databases are not touched:
docker run -d --name section110-neo4j -p 127.0.0.1:17474:7474 -p 127.0.0.1:17687:7687 -e NEO4J_AUTH=neo4j/section110local neo4j:5.26.34

When the container log says "Started", load the graph and run the checks:
DATA_DIR=data-section110 NEO4J_URI=bolt://127.0.0.1:17687 NEO4J_PASSWORD=section110local python loaders/load_neo4j.py
NEO4J_URI=bolt://127.0.0.1:17687 NEO4J_PASSWORD=section110local python checks/verify_section110.py --repo . --data data-section110 --output section110-evidence

Note: loaders/load_neo4j.py deletes everything in the Neo4j database it connects to.
Only point it at the separate container above.

To take the screenshot again, open http://localhost:17474/browser/, connect to
neo4j://localhost:17687, paste task12.cypher, run it and use the Table view.

This check covers only the graph. The Part 3 timings for all four databases are in
benchmark-results/20261204-101026-251303/.
