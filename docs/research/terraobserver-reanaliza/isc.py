import json,urllib.request as u
url='https://www.isc.ac.uk/fdsnws/event/1/query?starttime=1996-08-26&endtime=2026-08-26T02:52:09&minlatitude=27&maxlatitude=31&minlongitude=82&maxlongitude=87&minmagnitude=5&format=text'
a=u.urlopen(url,timeout=35).read().decode().splitlines()
print(json.dumps([x for x in a if x.split('|')[0].isdigit()]))
