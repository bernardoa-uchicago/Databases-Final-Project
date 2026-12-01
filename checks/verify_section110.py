"""Read-only verification. Run from anywhere; pass --repo and --output."""
import argparse, csv, json, os, statistics, sys, time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from neo4j import GraphDatabase
p=argparse.ArgumentParser()
p.add_argument('--repo',type=Path,required=True)
p.add_argument('--data',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args(); a.output.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(a.repo/'benchmarks'))
from run_part3 import CYPHER_12

def rows(name):
 with (a.data/(name+'.csv')).open(newline='') as f: return list(csv.DictReader(f))
variants={r['variant_id']:int(r['item_id']) for r in rows('item_variant')}
orders={r['order_id']:r for r in rows('orders') if r['status']!='cancelled'}
per_order=defaultdict(set); qty=Counter()
for r in rows('order_item'):
 if r['order_id'] in orders:
  item=variants[r['variant_id']]; per_order[r['order_id']].add(item)
  qty[(int(r['order_id']),item)]+=int(r['quantity'])
cats={r['category_id']:r['name'] for r in rows('category')}
items={int(r['item_id']):r for r in rows('item')}
headphones={i for i,r in items.items() if cats[r['category_id']]=='headphones'}
expected=Counter()
for basket in per_order.values():
 if basket & headphones:
  for i in basket:
   if basket & (headphones - {i}): expected[i]+=1
expected=[dict(item_id=i,name=items[i]['name'],orders_together=n) for i,n in sorted(expected.items(),key=lambda x:(-x[1],x[0]))[:3]]
collision_examples=[{'order_id':int(oid),'headphone_items':sorted(basket & headphones),'other_item':min(basket-headphones)} for oid,basket in per_order.items() if len(basket & headphones)>1 and basket-headphones]
d=GraphDatabase.driver(os.getenv('NEO4J_URI','bolt://localhost:7687'),auth=(os.getenv('NEO4J_USER','neo4j'),os.environ['NEO4J_PASSWORD']))
with d.session() as s:
 version=s.run('CALL dbms.components() YIELD name, versions, edition RETURN name, versions, edition').data()
 counts=s.run('MATCH (n) RETURN labels(n)[0] AS label, count(*) AS count ORDER BY label').data()
 rels=s.run('MATCH ()-[r]->() RETURN type(r) AS relationship, count(*) AS count ORDER BY relationship').data()
 timings=[]
 for _ in range(3):
  t=time.perf_counter(); result=s.run(CYPHER_12).data();timings.append((time.perf_counter()-t)*1000)
 assert result==expected, (result,expected)
 prof=s.run('PROFILE '+CYPHER_12);profile_rows=prof.data();summary=prof.consume()
 constraints=s.run('SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties RETURN *').data()
 sample=s.run('MATCH (c:Customer {customer_id:1})-[p:PURCHASED]->(i:Item)-[:IN_CATEGORY]->(k:Category) RETURN c.name AS customer, i.item_id AS item_id, i.name AS item, k.name AS category,p.order_id AS order_id,p.quantity AS quantity ORDER BY order_id, item_id LIMIT 8').data()
 # Check every purchase relationship against generated order and variant data.
 actual=s.run('MATCH ()-[p:PURCHASED]->(i:Item) RETURN p.order_id AS order_id,i.item_id AS item_id,p.quantity AS quantity').data()
 assert len(actual)==len(qty)
 actual_quantities={(r['order_id'],r['item_id']):r['quantity'] for r in actual}
 assert len(actual_quantities)==len(actual), 'Duplicate purchase relationships'
 assert actual_quantities==dict(qty), 'Purchase quantities differ'
 checks={'task12_matches_independent_csv_count':True,'all_purchase_quantities_match_csv':True,'purchase_relationships_checked':len(actual),'orders_with_multiple_headphones_and_non_headphone':len(collision_examples),'double_count_example':collision_examples[:1]}
 def plan(v):
  if isinstance(v,dict): return {str(k):plan(x) for k,x in v.items()}
  if isinstance(v,(tuple,list)):return [plan(x) for x in v]
  if v is None or isinstance(v,(str,float,int,bool)):return v
  return str(v)
 evidence=dict(verified_at_utc=datetime.now(timezone.utc).isoformat(),version=version,source_data_summary=json.loads((a.data/'summary.json').read_text()),nodes=counts,relationships=rels,task12_query=CYPHER_12,task12_results=result,task12_runs_ms=timings,task12_median_ms=statistics.median(timings),constraints=constraints,sarah_sample=sample,checks=checks,profile=plan(summary.profile))
 (a.output/'verification.json').write_text(json.dumps(evidence,indent=2)+'\n')
 (a.output/'task12.cypher').write_text(CYPHER_12+';\n')
 print(json.dumps({k:v for k,v in evidence.items() if k not in ('profile','constraints','task12_query')},indent=2))
d.close()
