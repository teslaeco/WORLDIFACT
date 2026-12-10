import urllib.request as u,urllib.parse as p,json
flt="Collection/Name eq 'SENTINEL-1' and OData.CSC.Intersects(area=geography'SRID=4326;POINT(85.515 28.271)') and ContentDate/Start gt 2026-08-11T00:00:00.000Z and ContentDate/Start lt 2026-08-26T02:52:10.000Z and contains(Name,'_IW_SLC_')"
url='https://catalogue.dataspace.copernicus.eu/odata/v1/Products?'+p.urlencode({'$filter':flt,'$select':'Id,Name,ContentDate,PublicationDate','$top':100})
d=json.load(u.urlopen(url,timeout=45))
print(json.dumps(d.get('value',d)))