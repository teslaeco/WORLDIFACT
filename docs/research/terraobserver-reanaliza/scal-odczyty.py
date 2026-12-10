import json,sys
records={}
for name in sys.argv[1:]:
    with open(name) as stream:
        for line in stream:
            if line.strip():
                row=json.loads(line)
                if row[0] not in records or row[2] is not None:
                    records[row[0]]=row[:4]
for key in sorted(records):print(json.dumps(records[key]))
