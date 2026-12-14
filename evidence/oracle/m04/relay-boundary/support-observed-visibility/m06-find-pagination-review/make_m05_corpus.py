import json
from review_find import fixture,corpus
from review_producer import project
raw,expected=corpus();g,d,a=fixture(raw,(12000,24000,32000))
row=project(g,a,find_many=['needle','absent'])
assert row['searches'][0]['matches']==expected
assert row==project(g,d,find_many=['needle','absent'])
with open('m05-corpus.json','w',encoding='utf-8') as f:json.dump(row,f,ensure_ascii=False,separators=(',',':'))
print('M04_PRODUCER_ALTERNATE_CANONICAL_EQUAL',row['segment_count'])
