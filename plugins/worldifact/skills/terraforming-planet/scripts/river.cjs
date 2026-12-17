'use strict';
// Terraforming Planet by WORLDIFACT. Only local inputs, Node built-ins and an optional new output file.
const fs = require('node:fs');
const {inflateSync} = require('node:zlib');
const {createHash} = require('node:crypto');
const M = require('./model.cjs');
const data = require('./data/catalog.json');
const base='https://worldifact.com/apps/planet/water/#';
const atlas=Object.fromEntries(["texas","newmexico","nevada","arizona","utah","china","china-irtysh","uzbekistan","syria","palestine","murray","murchison","flinders","kimberley","dawson","rionegro","santa","saofrancisco","columbia-nevada","snake-utah","ohio-newmexico","mississippi-texas","missouri-arizona","saudi-najd","saudi-south","jordan-med","nile-dongola","senegal-adrar","niger-gulf","atbara-red","rummah-west","hanifa-north","bisha-east"].map(k=>[k,base+k]));
const proposals={"columbia-nevada":"Columbia → Nevada · Nevada","snake-utah":"Snake → Utah · Utah","ohio-newmexico":"Ohio → Pecos · New Mexico","mississippi-texas":"Mississippi → Rio Grande · Texas","missouri-arizona":"Missouri → Colorado · Arizona","saudi-najd":"Yanbu → Najd → Gulf · Saudi Arabia","saudi-south":"Al Khobar → Al Lith · Saudi Arabia","jordan-med":"Jordan → Mediterranean · Palestine & Israel","nile-dongola":"Nile → Western Desert · Sudan & Egypt","senegal-adrar":"Senegal → Mauritanian Sahara · Mauritania","niger-gulf":"Niger → Gulf of Sidra · Mali to Libya","atbara-red":"Atbara → Red Sea · Sudan","rummah-west":"Wadi al-Rummah → Tabuk → Red Sea · Saudi Arabia","hanifa-north":"Wadi Hanifa → North Gulf coast · Saudi Arabia","bisha-east":"Wadi Bisha → Eastern Gulf coast · Saudi Arabia"};
const continents={"Africa":["nile-dongola","senegal-adrar","niger-gulf","atbara-red"],"Asia":["china","china-irtysh","uzbekistan","syria","palestine","saudi-najd","saudi-south","jordan-med","rummah-west","hanifa-north","bisha-east"],"North America":["texas","newmexico","nevada","arizona","utah","columbia-nevada","snake-utah","ohio-newmexico","mississippi-texas","missouri-arizona"],"South America":["rionegro","santa","saofrancisco"],"Australia":["murray","murchison","flinders","kimberley","dawson"]};
const atlasNote='Open the online ocean atlas to inspect a separate route. An atlas link does not establish a feasible desert diversion.';
const routes = Object.keys(M.cases).filter(id => id!=='user');
const studies = Object.keys(data.studies);
const options = {
  flow:[0,100,0], days:[1,365,365], loss:[0,80,15], evap:[0,4000,1800],
  reserve:[0,100,50], crop:[100,1800,650]
};
const help = `Terraforming Planet by WORLDIFACT · offline screening · Node.js 18+
node river.cjs --list
node river.cjs --atlas
node river.cjs <preset> [--strategy valley|short|protect] [--via longitude,latitude]
  [--flow 0..100] [--days 1..365] [--pump on|off] [--depths 4,4,4] [--basins excavated|terrain]
  [--evap 0..4000] [--loss 0..80] [--reserve 0..100] [--crop 100..1800]
  [--out new-file.geojson]
Free offline model. Defaults are 0 m³/s, 365 days, pumps off, 4 m per lake (0..10 m),
1800 mm/year net evaporation, 15% loss, 50% to coast, 650 mm/year crop deficit.
Start with gravity. Compare these trials to see how a higher lake level affects storage.
node river.cjs colorado --flow 10 --depths 4,4,4
node river.cjs colorado --flow 10 --depths 8,4,4
To estimate an uphill transfer, compare the same scenario with --pump on.
Each lake has a side channel. With pumps off, an uphill branch cannot feed its lake.
Terrain mode uses depressions where available (default depth 1 m), otherwise excavated lakes.
Use --atlas for online river maps and hypothetical transfers. The six regional constraints still apply offline.
This model estimates a water balance for restoration experiments. It cannot forecast climate.
File names only, in the working directory. Existing files are never replaced.
Read references/METHOD.md for definitions, uncertainty and examples.`;
function check(ok,msg){ if(!ok) throw Error(msg); }
function numeric(s,min,max,label){
  check(/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(s) && +s>=min && +s<=max, label+' must be between '+min+' and '+max+'.');
  return +s;
}
function parse(argv){
  const [id,...args]=argv;
  check(routes.includes(id)||studies.includes(id)||Object.hasOwn(atlas,id),'Unknown preset. Use --list for supported study areas.');
  const o=Object.create(null);
  for(let i=0;i<args.length;i+=2){
    const key=args[i].slice(2);
    check(args[i].startsWith('--') && (Object.hasOwn(options,key)||['out','strategy','pump','depths','via','basins'].includes(key)),
      'Unsupported option. Use --help for valid arguments.');
    check(!Object.hasOwn(o,key)&&args[i+1]!==undefined,'Use one value for --'+key+'.');
    o[key]=args[i+1];
  }
  for(const [k,[min,max,def]] of Object.entries(options))o[k]=numeric(o[k]??String(def),min,max,k);
  check(Number.isInteger(o.days),'Operating days must be a whole number.');
  o.pump??='off';
  check(['on','off'].includes(o.pump),'Use --pump on or --pump off.');
  o.strategy??='valley';
  check(['valley','short','protect'].includes(o.strategy),'Use valley, short or protect.');
  o.basins??='excavated';
  check(['excavated','terrain'].includes(o.basins),'Use --basins excavated or --basins terrain.');
  if(o.depths!==undefined){
    o.depths=o.depths.split(',').map(d=>numeric(d,0,10,'Lake depth'));
    check(o.depths.length===3,'Supply exactly three lake depths in metres.');
  }
  if(o.via!==undefined){
    const pair=o.via.split(',');
    check(pair.length===2,'Use longitude,latitude in decimal degrees.');
    o.via=[numeric(pair[0],-180,180,'Longitude'),numeric(pair[1],-90,90,'Latitude')];
  }
  if(o.out!==undefined)check(/^[A-Za-z0-9][A-Za-z0-9_-]{0,80}\.geojson$/.test(o.out),
    'Choose a new GeoJSON filename, for example nile-1.geojson. No folders or spaces.');
  return {id,o};
}
function readOverlay(file,hash){
  const bytes=fs.readFileSync(file);
  check(createHash('sha256').update(bytes).digest('hex')===hash,'Overlay integrity check failed. Get a fresh package.');
  return JSON.parse(bytes.toString('utf8'));
}
function load(id){
  const key=M.mapKey(id), checks=data.sha256[key];
  check(checks,'Grid unavailable.');
  const raw=require('./data/'+key+'.json');
  function unzip(name){
    const buf=inflateSync(Buffer.from(raw[name],'base64'),{maxOutputLength:8*1024*1024});
    check(createHash('sha256').update(buf).digest('hex')===checks[name],'Integrity check failed. Get a fresh package.');
    return buf;
  }
  const bytes=unzip('z');
  if(require('node:os').endianness()==='BE') bytes.subarray(0,M.specs[key].w*M.specs[key].h*2).swap16();
  const g=M.grid(key,bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength));
  g.mask=unzip('mask');
  check(g.mask.length===g.Z.length,'Incorrect mask dimensions.');
  for(let i=0;i<g.Z.length;i++) if(i%g.w)g.Z[i]+=g.Z[i-1];
  const view=key==='north'?M.northGrid(g,id):g;
  // Match the web map's river exclusions, including the displayed centre lines.
  const overlays=readOverlay(__dirname+'/data/river-lines.json','21b0331efb6f92b3e96ef5e4e6956d479bd43e34c6ee131bf786443e8bf75730');
  view.lines=overlays.index[id].map(i=>overlays.lines[i]);
  const area=data.regionalInfo[id]?.area;
  if(area)for(const [,pts] of readOverlay(__dirname+'/../references/wadi-attribution.json','f5e8d8c11b6876f45d6c40d9159a361ab1e85a536fb188674b1889436e16f787')[area].lines)view.lines.push(pts);
  return view;
}
function climate(id){
  const {lon,lat,jan,jul,url}=data.climate[id];
  const month=({t,p})=>({temperature_C:t,precipitation_mm_day:p});
  return {reference_point:[lon,lat],source:'NASA POWER · MERRA-2 · 2001–2020',january:month(jan),july:month(jul),url};
}
const round=x=>Number(x.toFixed(7));
function simulate(argv){
  const {id,o}=parse(argv);
  if(Object.hasOwn(atlas,id)&&!routes.includes(id)&&!studies.includes(id)){
    check(argv.length===1,'Online map only. Open the link to adjust the scenario.');
    return {report:{id,status:'atlas_only',map:atlas[id],ocean_atlas:atlas[id],note:atlasNote,...(Object.hasOwn(proposals,id)?{hypothetical:true,transfer:proposals[id]}:{})}};
  }
  const preset={id,map:base+id,climate:climate(id)};
  if(Object.hasOwn(atlas,id))Object.assign(preset,{ocean_atlas:atlas[id],atlas_note:atlasNote});
  if(studies.includes(id)){
    const {title,result,pointA,pointB,why,links}=data.studies[id];
    return {report:{...preset,status:'screened_out',title,result,pointA,pointB,why,links,
      note:'Archived regional check only. No route, lake sites or water allocation. Scenario settings do not override the geographic screen.'}};
  }
  const g=load(id), via=o.via?M.cell(g,...o.via):-1;
  check(!o.via||via>=0,'Waypoint outside this preset. Supply longitude,latitude inside the study grid.');
  const t=M.solve(g,M.cell(g,...g.src),M.cell(g,...g.to),o.strategy,via);
  const sites=M.planLakes(g,t,o.basins==='terrain');
  check(sites.length===3,'Three unique off-channel lake locations could not be placed.');
  o.depths??=sites.map(site=>site.kind==='natural'?1:4);
  const L=M.estimateLakes(g,t,sites,o.depths.map(depth=>({depth,enabled:depth>0})));
  const d=M.budget(t,L,{...o,q:o.flow,pump:o.pump==='on',bore:false,cf:30});
  const [continent,source,region,countries,note]=M.cases[id];
  const wadi=!!data.regionalInfo[id]?.wadi;
  const setting={strategy:o.strategy,flow_m3_s:o.flow,intake_days_per_year:o.days,pumps:o.pump,
    basin_mode:o.basins,depths_m:o.depths,net_evaporation_mm_year:o.evap,conveyance_loss_pct:o.loss,coastal_share_pct:o.reserve,
    crop_deficit_mm_year:o.crop,pump_efficiency_pct:75,irrigation_efficiency_pct:80,
    requested_via:o.via??null,via_cell:via>=0?M.ll(g,via):null};
  const terrain={source:continent==='Africa'?'Copernicus DEM GLO-30, aggregated':'NOAA ETOPO 2022',
    grid_ns_km:round(111.195/g.p),land_cells:t.path.length,land_km:round(t.km),shore_step_km:round(t.shoreKm),
    total_km:round(t.km+t.shoreKm),intake_m:t.h[0],coastal_land_m:t.h.at(-1),grid_peak_m:t.h[t.high],
    highest_above_intake_m:t.net,peak_cell:t.xy[t.high],max_land_grade_pct:round(t.maxSlope),
    cumulative_lift_m:d.lift,gravity_candidate_on_grid:d.lift===0};
  let profile;
  if((id==='nile'||id==='niger'||wadi)&&o.strategy==='valley'&&via<0){
    const ref=require('./data/native.json')[id];
    if(ref?.xy.length===t.path.length&&t.xy.every(([x,y],j)=>Math.abs(x-ref.xy[j][0])+Math.abs(y-ref.xy[j][1])<1e-7)){
      const qa=ref.qa;
      terrain.native_GLO30_surface_check={samples:qa.path_positions,peak:qa.peak,
        max_adjacent_dz_m:qa.max_adjacent_dz_m,max_tile_edge_dz_m:qa.max_adjacent_dz_at_tile_edge_m};
      profile={surface_m_at_land_vertices:ref.z,surface_min_max_m_per_land_segment:ref.bands};
    }
  }
  const lakes=L.items.map((lake,j)=>{
    const b=lake.branch;
    return {
      number:j+1,point:lake.point,split_point:b.xy[0],split_km:round(t.s[lake.a]),
      terrain_m:b.h.at(-1),branch_length_km:round(b.km),branch_ascent_m:b.up,
      feedBlocked:lake.feedBlocked,main_route_blocked:d.blocked,
      replacement_power_at_target_kW:round(lake.makeupMW*1000),
      active_target_evaporation_Mm3_year:round(lake.feedBlocked?0:lake.area*o.evap/1000),
      type:lake.kind,depth_m:lake.depth,max_depth_m:lake.maxDepth,spill_depth_m:lake.spillDepth,
      target_area_km2:round(lake.area),target_storage_Mm3:round(lake.volume),enabled:lake.enabled
    };
  });
  const water={assumed_intake_Mm3_year:round(d.intake),assumed_conveyance_loss_Mm3_year:round(d.loss),
    target_evaporation_Mm3_year:round(L.area*o.evap/1000),excluded_evaporation_Mm3_year:round(d.sideEvap),
    active_evaporation_Mm3_year:round(d.evap),potential_margin_Mm3_year:round(d.margin),
    uphill_blocked:d.blocked,blocked_branches:d.sideBlocked,net_deliverable_Mm3_year:round(d.flow),
    allocated_to_coast_Mm3_year:round(d.reserve),allocated_to_irrigation_Mm3_year:round(d.flow-d.reserve),
    hypothetical_crop_ceiling_ha:round(d.irrig),required_pump_MW_at_input_flow:round(d.energy),
    enabled_pump_MW_at_input_flow:o.pump==='on'?round(d.energy):0,
    branch_makeup_kW:round(d.sidePower),
    total_enabled_pump_MW:round((o.pump==='on'?d.energy:0)+d.sidePower/1000),
    target_storage_Mm3:round(L.volume),storage_on_unblocked_feeds_Mm3:round(d.reachableVolume),
    earliest_fill_years:Number.isFinite(d.fillYears)?round(d.fillYears):null};
  const status=o.flow===0?'zero_diversion':d.blocked?'lift_needed':d.margin<=0?'no_net_delivery':'positive_scenario_balance';
  const warning='Educational scenario. No measured surplus, legal allocation, engineering design or guaranteed coastal return. '
    +(wadi?'Seasonal channel. No continuous supply assumed. ':'')
    +(d.lift===0?'The regional grid has no uphill steps. Gravity flow still needs local hydraulic checks. ':d.blocked?'Pumps are off. The model blocks uphill delivery. Required power is hypothetical. ':'The model assumes a separate lift at each uphill step. ')
    +(d.sideBlocked?'Uphill lake branches are blocked. Their evaporation is excluded. No finite time to fill all targets. ':'')
    +(L.items.some((l,j)=>l.depth<o.depths[j])?'At least one depth was limited to the terrain basin ceiling. ':'')
    +'Delivery assumes filled active lakes on unblocked feeds. Side-channel power only replaces evaporation. The model omits friction, soil drainage, salt transport and climate feedbacks.';
  const report={...preset,status,continent,source,destination:region,water_body:M.coastalRoutes[id],
    intake_cell:t.xy[0],coastal_cell:t.xy.at(-1),estimated_shore:t.outlet,setting,terrain,lakes,water,warning};
  if(via<0&&o.strategy==='valley'){report.preset_context=countries;report.preset_note=note;}
  if(wadi)report.attribution='© OpenStreetMap contributors · https://www.openstreetmap.org/copyright · ODbL 1.0';
  const point=(coordinates,role,extra={})=>({type:'Feature',geometry:{type:'Point',coordinates},properties:{role,...extra}});
  // Keep the map's role names and site/feeder relationships for GIS consumers.
  const sideFeatures=L.items.flatMap((r,i)=>{
    const b=r.branch;
    const props={lake_number:i+1,enabled:r.enabled,hypothetical:true,split_km:t.s[r.a],branch_length_km:b.km,
      branch_ascent_m:b.up,branch_uphill_blocked:r.feedBlocked,main_route_blocked:d.blocked,
      replacement_power_at_target_kW:r.makeupMW*1000,active_target_evaporation_Mm3_year:r.feedBlocked?0:r.area*o.evap/1000};
    return [
      {type:'Feature',geometry:{type:'LineString',coordinates:b.xy},
        properties:{...props,role:'lake_branch',label:'Hypothetical side channel '+(i+1),height_grid_m:b.h}},
      point(r.point,'lake',{...props,label:'Hypothetical lake '+(i+1),type:r.kind,depth_m:r.depth,
        terrain_m:b.h.at(-1),area_km2:r.area,storage_Mm3:r.volume,max_depth_m:r.maxDepth,spill_depth_m:r.spillDepth})
    ];
  });
  const features=[
    {type:'Feature',geometry:{type:'LineString',coordinates:[...t.xy,t.outlet]},properties:{
      role:'hypothetical_branch',id,source,destination:region,map:base+id,status,warning,
      basin_mode:o.basins,required_pump_MW:d.energy,strategy:o.strategy,gravity_candidate_on_grid:terrain.gravity_candidate_on_grid,total_km:terrain.total_km,grid_peak_m:terrain.grid_peak_m,lift_m:d.lift,
      flow_m3_s:o.flow,intake_days_yr:o.days,pumps:o.pump,loss_pct:o.loss,evap_mm_year:o.evap,
      coastal_share_pct:o.reserve,crop_deficit_mm_year:o.crop,...water,
      elevation_source:terrain.source,waterway_source:report.attribution||'Natural Earth'
    }},
    point(t.xy[0],'intake_cell',{source,elevation_m:t.h[0]}),
    point(t.xy.at(-1),'last_land_cell',{elevation_m:t.h.at(-1)}),
    point(t.outlet,'estimated_coast',{water_body:report.water_body}),
    ...sideFeatures
  ];
  if(via>=0)features.push(point(M.ll(g,via),'via_cell'));
  const credit='Copernicus GLO-30 · NOAA ETOPO 2022 · NASA Blue Marble NG, POWER · CRU TS 4.09 · Natural Earth · Desert mask adapted from Beck et al. (2023), doi:10.1038/s41597-023-02549-6, CC BY 4.0';
  return {report,file:o.out,collection:{type:'FeatureCollection',credit:credit+(wadi?' · '+report.attribution:''),features,scenario:report,native_GLO30_profile:profile}};
}
function run(argv){
  if(!argv.length || (argv.length===1 && argv[0]==='--help'))return console.log(help);
  if(argv.length===1 && argv[0]==='--atlas')return console.log(JSON.stringify({note:atlasNote,maps:atlas,hypothetical_transfers:proposals,continents},null,2));
  if(argv.length===1 && argv[0]==='--list'){
    for(const id of routes)console.log(id+' · '+M.cases[id].slice(0,3).join(' · ')+' · '+base+id);
    for(const id of studies)console.log(id+' · regional check only · '+data.studies[id].title+' · '+base+id);
    return;
  }
  const {report,file,collection}=simulate(argv);
  if(file){
    fs.writeFileSync(file,JSON.stringify(collection)+'\n',{flag:'wx',mode:0o600});
    report.created=file;
  }
  console.log(JSON.stringify(report,null,2));
}
if(require.main===module){
  try{run(process.argv.slice(2));}
  catch(e){console.error(e.code==='EEXIST'?'File already exists. Choose a new name.':e.message);process.exitCode=1;}
}
module.exports={simulate,routes,studies};
