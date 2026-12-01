HOW TO RERUN ON YOUR GROUP'S FINAL DATA
Run these from the repository root, using Python 3.10+ and the repository requirements. The generator writes a full dataset; use a NEW output directory so that you do not mix new events with old CSV files.

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python generator/generate_data.py --out data-section110 --seed 42

Start a separate graph container, keeping the group's existing ports/data untouched:
docker run -d --name section110-neo4j -p 127.0.0.1:17474:7474 -p 127.0.0.1:17687:7687 -e NEO4J_AUTH=neo4j/section110local neo4j:5.26.33

Wait until the container log says "Started", then run:
DATA_DIR=data-section110 NEO4J_URI=bolt://127.0.0.1:17687 NEO4J_PASSWORD=section110local python loaders/load_neo4j.py

IMPORTANT: loaders/load_neo4j.py deletes the contents of the Neo4j database to which it connects. These commands direct it to the separate container above. Do not point this loader at an existing graph you need to preserve.

Place verify_section110.py in the repository checks/ directory and run:
NEO4J_URI=bolt://127.0.0.1:17687 NEO4J_PASSWORD=section110local python checks/verify_section110.py --repo . --data data-section110 --output section110-evidence

For a fresh screenshot: open http://localhost:17474/browser/, connect to neo4j://localhost:17687 as neo4j with the container password, paste docs/section-1-10/task12.cypher, click Run, and use Table view. Capture the query and all three rows. Replace the supplied screenshot/results/counts if you use a different dataset.

For the complete Part 3 timings, all four databases must be loaded from the SAME final dataset. Then run ./scripts/test_part3.sh (or --optimize for before/after). Use the actual benchmark outputs in Part 3. A local graph verification is not an all-store performance evaluation.

LOCAL VERIFICATION INSTANCE
The verification instance created for this work is named database-section110-neo4j. It was stopped after verification to free memory. Its graph remains in that container. To inspect it again on this computer:
docker start database-section110-neo4j
Then open http://localhost:17474/browser/ and connect to localhost:17687 using neo4j / section110local. Stop it afterward with docker stop database-section110-neo4j. Do not start the separate rerun container above on the same ports at the same time.

SOURCES INSPECTED
Report: /Users/seb/Downloads/DATABASE PROJECT (1).pdf, pages 10-11.
Assignment: /Users/seb/Downloads/Database-Project.pdf, pages 5, 8 and 11.
Repository commit: 46b5d463d21e10de2df7a432b2cf6fd5dcbf87d3.
Neo4j documentation: https://neo4j.com/docs/getting-started/data-modeling/relational-to-graph-modeling/
The report already includes that Neo4j reference. Keep it, with its summary and reflection; add the separate AI citation for this work.
