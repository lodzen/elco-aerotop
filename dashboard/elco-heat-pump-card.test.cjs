const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../custom_components/elco_aerotop/frontend/elco-heat-pump-card.js"), "utf8");
const env = {
  clearTimeout, setTimeout, CustomEvent,
  document: { createElement: () => ({content:{querySelector:()=>({textContent:""})}}) },
  HTMLElement: class {}, customElements:{get:()=>null,define(){}},window:{},
};
const api = vm.runInNewContext(source + "\n;({operation, resolveSources, temperature, numberFormat, zoneList, registryFor, selectedDevice, resolvedPalette, ElcoHeatPumpCard, ElcoHeatPumpEditor, OPTIONS})", env);
const state = (value, attributes={}) => ({state:value,attributes});
function mockVisibilityElement(dataset) {
  const classes = new Set();
  return {dataset,hidden:false,classList:{toggle(name,on){on?classes.add(name):classes.delete(name)},contains:name=>classes.has(name)}};
}
function fixture() {
  const values = {run:"on",controller:"Compressor 1 on",heat:"on",request:"on",q3:"off",online:"on"};
  const hass = {states:{},connection:{connected:true},config:{unit_system:{temperature:"°C"}}};
  const sources = {};
  for(const [role,value] of Object.entries(values)){
    const id="sensor."+role;sources[role]={id};hass.states[id]=state(value);
  }
  return {hass,sources,read:(cfg={})=>api.operation(hass,sources,cfg,Date.now())};
}

test("external meters keep units and reject wrong or unusable readings", () => {
  const {meterReading}=vm.runInNewContext("({meterReading})",env);
  const id="sensor.meter",binding={id},hass={states:{},connection:{connected:true}};
  const read=(role,value,kind,unit,extra={})=>{
    hass.states[id]=state(value,{device_class:kind,unit_of_measurement:unit,...extra});
    return meterReading(hass,binding,role);
  };
  assert.equal(meterReading(hass,binding,"meterEnergy"),null);
  assert.equal(read("meterPower","0","power","W"),"0 W");
  assert.equal(read("meterPower","1.45","power","kW"),"1.45 kW");
  assert.equal(read("meterEnergy","0","energy","kWh",{state_class:"total_increasing"}),"0 kWh");
  assert.equal(read("meterEnergy","1","energy","MWh",{state_class:"total"}),"1 MWh");
  assert.equal(read("meterEnergy","3","energy","kWh",{state_class:"measurement"}),null);
  for(const bad of ["unknown","unavailable","NaN","-1","1e999","4 W","0x20","",true]){
    assert.equal(read("meterPower",bad,"power","W"),null);
  }
  assert.equal(read("meterPower","15","power","W",{restored:true}),null);
  assert.equal(read("meterPower","15","energy","kWh"),null);
  assert.equal(read("meterEnergy","15","energy","W"),null);
  hass.formatEntityState=entity=>entity.state.replace(".",",")+" kWh";
  assert.equal(read("meterEnergy","32.56","energy","kWh"),"32,56 kWh");
  hass.connection.connected=false;
  assert.equal(read("meterPower","3","power","W"),null);
});

test("meter readings are explicit and cannot affect a route or temperature",()=>{
  const {hass,sources,read}=fixture();
  const before=read();
  const entities={meterPower:"sensor.dedicated_power",meterEnergy:"sensor.dedicated_energy"};
  const auto=api.resolveSources([],{},1);
  assert.equal(auto.meterEnergy,undefined);
  Object.assign(sources,api.resolveSources([],{entities},1));
  assert.equal(sources.meterEnergy.id,entities.meterEnergy);
  hass.states[entities.meterPower]=state("4000",{device_class:"power",unit_of_measurement:"W"});
  hass.states[entities.meterEnergy]=state("12",{device_class:"energy",unit_of_measurement:"kWh"});
  assert.deepEqual(read(),before);
});

test("tile subtitles describe the state in each supported language", () => {
  const {translator} = vm.runInNewContext("({translator})", env);
  const keys = ["running", "idle", "qOn", "qOff", "qUnknown"];
  const expected = {
    en: ["Running", "Idle", "Output on (Q3)", "Output off (Q3)", "Output unknown (Q3)"],
    de: ["Läuft", "Inaktiv", "Ausgang ein (Q3)", "Ausgang aus (Q3)", "Ausgang unbekannt (Q3)"],
    fr: ["En marche", "En veille", "Sortie active (Q3)", "Sortie inactive (Q3)", "Sortie inconnue (Q3)"],
  };
  for (const [language, labels] of Object.entries(expected)) {
    assert.deepEqual(keys.map(translator({language})), labels);
  }
});

test("card catalogs cover every English key and follow the active HA profile", () => {
  const {CARD_MESSAGES, translator} = vm.runInNewContext("({CARD_MESSAGES, translator})", env);
  for (const messages of Object.values(CARD_MESSAGES)) {
    assert.deepEqual(Object.keys(messages).sort(), Object.keys(CARD_MESSAGES.en).sort());
    for (const label of Object.values(messages)) assert.ok(label.trim());
  }
  for (const language of ["fr", "fr-FR", "fr-CH", "FR_ca"]) {
    const t = translator({language, locale:{language:"de"}});
    assert.equal(t("supply"), "Température de départ de la pompe à chaleur");
    assert.equal(t("refresh"), "Actualiser les mesures");
  }
  assert.equal(translator({locale:{language:"fr"}})("flow"), "Départ");
  assert.equal(translator({language:"it"})("flow"), CARD_MESSAGES.en.flow);
  env.document.documentElement = {lang:"fr"};
  try {
    assert.equal(env.window.customCards[0].name, "Pompe à chaleur ELCO");
    CARD_MESSAGES["fr-ch"] = {flow:"Départ CH"};
    assert.equal(translator({language:"fr-CH"})("flow"), "Départ CH");
    assert.equal(translator({language:"fr-CH"})("refresh"), CARD_MESSAGES.fr.refresh);
    CARD_MESSAGES.it = {};
    assert.equal(translator({language:"it"})("refresh"), CARD_MESSAGES.en.refresh);
  } finally {
    delete CARD_MESSAGES["fr-ch"];
    delete CARD_MESSAGES.it;
    delete env.document.documentElement;
  }
});

test("numeric line 8006 drives the same route across languages and rejects unknown codes", () => {
  const {hass, read} = fixture();
  for (const label of ["Compressor 1 on", "Verdichter 1 ein", "Compresseur 1 en marche"]) {
    hass.states["sensor.controller"] = state(label, {status_code:46});
    assert.equal(read().route, "heat");
    hass.states["sensor.run"].state = "off";
    assert.equal(read().conflict, true);
    hass.states["sensor.run"].state = "on";
  }
  for (const [code, special] of [[2,"fault"], [125,"defrost"], [209,"cooling"], [999,""]]) {
    hass.states["sensor.controller"] = state("Compressor 1 on", {status_code:code});
    assert.equal(read().special, special);
    assert.equal(read().route, "none");
  }
});

test("room mode follows the selected thermostat in English and German", () => {
  const {roomMode, translator} = vm.runInNewContext("({roomMode, translator})", env);
  const thermostat = {id: "climate.zone_2"};
  const hass = {states: {"climate.zone_1": state("heat", {preset_mode: "comfort"})}};
  assert.equal(roomMode(hass, thermostat), null);
  for (const [hvac, preset, english, german] of [
    ["heat", "comfort", "Comfort", "Komfort"], ["heat", "eco", "Reduced", "Reduziert"],
    ["auto", undefined, "Automatic", "Automatik"], ["cool", "Protection", "Protection", "Schutzbetrieb"],
    ["heat", undefined], ["heat", "other"], ["off", "comfort"], ["unavailable", "eco"],
  ]) {
    hass.states[thermostat.id] = state(hvac, {preset_mode: preset});
    const mode = roomMode(hass, thermostat);
    if (english) {
      assert.equal(translator({language: "en"})(mode), english);
      assert.equal(translator({language: "de"})(mode), german);
    } else assert.equal(mode, null);
  }
  hass.states[thermostat.id] = state("auto", {restored: true});
  assert.equal(roomMode(hass, thermostat), null);
});

test("single heating or tank route, simultaneous outputs, Q3 alone and idle heat demand",()=>{
  const {hass,read}=fixture();assert.equal(read().route,"heat");
  hass.states["sensor.q3"].state="on";assert.equal(read().route,"none");
  hass.states["sensor.heat"].state="off";assert.equal(read().route,"tank");
  assert.equal(read({layout:"justHeat"}).route,"none");
  hass.states["sensor.controller"].state="No request";hass.states["sensor.run"].state="off";
  assert.equal(read().q3,true);assert.equal(read().running,false);assert.equal(read().route,"none");
  hass.states["sensor.q3"].state="off";hass.states["sensor.heat"].state="on";
  assert.equal(read().heat,true);assert.equal(read().running,false);
});
test("conflicting, missing, opaque, special and stale signals stay conservative",()=>{
  const {hass,sources,read}=fixture();
  hass.states["sensor.run"].state="off";assert.equal(read().conflict,true);
  hass.states["sensor.run"].state="on";
  for(const code of ["123","Defrost","Cooling","Störung","unavailable"]){
    hass.states["sensor.controller"].state=code;assert.equal(read().route,"none");
  }
  hass.states["sensor.controller"].state="Compressor 1 on";
  hass.states["sensor.q3"].state="unavailable";assert.equal(read().route,"none");
  hass.states["sensor.q3"].state="off";hass.states["sensor.online"].state="off";assert.equal(read().stop,"offline");
  hass.states["sensor.online"].state="on";sources.freshness={id:"sensor.sample_time"};
  assert.equal(read().stop,"stale");hass.states["sensor.sample_time"]=state("2000-01-01T10:00:00Z");
  assert.equal(read().stop,"stale");hass.states["sensor.sample_time"].state=new Date().toISOString();
  assert.equal(read().route,"heat");assert.equal(read({show_route:false}).route,"none");
});
test("temperature units, zero, signed differences and unavailable readings",()=>{
  const hass={states:{},config:{unit_system:{temperature:"°F"}},locale:{language:"de",number_format:"decimal_comma"}};
  hass.states["sensor.flow"]=state("32",{unit_of_measurement:"°F"});
  hass.states["sensor.return"]=state("2",{unit_of_measurement:"°C"});
  assert.equal(api.temperature(hass,{id:"sensor.flow"}),0);
  assert.equal(api.temperature(hass,{id:"sensor.flow"})-api.temperature(hass,{id:"sensor.return"}),-2);
  assert.equal(api.numberFormat(hass).format(-2),"-2,0");
  for(const v of ["unavailable","unknown","","NaN","Infinity"]){hass.states["sensor.flow"].state=v;assert.equal(api.temperature(hass,{id:"sensor.flow"}),null)}
  hass.states["climate.example"]=state("auto",{temperature:68});
  assert.equal(api.temperature(hass,{id:"climate.example",attr:"temperature"}),20);
});
test("renamed entities, zone isolation, optional overrides and controller family differences",()=>{
  const keys=[
    ["sensor.renamed","outside_temperature"],["sensor.first_loop","heating_circuit_flow_temperature"],
    ["sensor.another_loop","zone_2_heating_flow_temperature"],["climate.second","zone_2_thermostat"],
    ["sensor.first_target","heating_circuit_flow_setpoint_temperature"],
    ["water_heater.tank","domestic_hot_water"],
  ];
  const rows=keys.map(([entity_id,key])=>({entity_id,unique_id:"example-gateway_"+key}));
  const second=api.resolveSources(rows,{},2);
  assert.equal(second.outside.id,"sensor.renamed");assert.equal(second.circuit,undefined);
  assert.equal(second.hkTarget,undefined);assert.equal(second.heat.attr,"hvac_action");
  assert.equal(second.roomTarget.attr,"temperature");assert.equal(second.water.attr,"current_temperature");
  assert.equal(second.thermostat.id,"climate.second");
  assert.equal(second.waterHeater.id,"water_heater.tank");
  assert.equal(api.resolveSources(rows,{},1).thermostat,undefined);
  assert.equal(api.resolveSources(rows,{entities:{hkTarget:"sensor.manual_target"}},2).hkTarget.id,"sensor.manual_target");
});
test("hot-water estimate is opt-in, follows renamed entities and never replaces an unavailable Q3",async()=>{
  const card=makeCard();
  const editor=Object.create(api.ElcoHeatPumpEditor.prototype);
  Object.assign(editor,{form:{},isConnected:true});
  card.fields.tank={...mockVisibilityElement({}),setAttribute(){},hasAttribute:()=>false};
  const row=(id,key)=>({entity_id:"binary_sensor."+id,unique_id:"example_"+key,platform:"elco_aerotop",device_id:"example"});
  const estimate=row("renamed","dhw_charging"), q3=row("reported","dhw_output_active");
  const run=row("running","heat_pump_running"), heat=row("circuit","zone_1_heating_active");
  const hass={states:{},entities:{},connection:{connected:true},callWS:async()=>hass.entities};
  hass.states[run.entity_id]=state("on");
  hass.states[heat.entity_id]=state("off");
  hass.states[estimate.entity_id]=state("on",{friendly_name:"Tank signal"});
  async function render(rows,entities={}) {
    hass.entities=Object.fromEntries(rows.map(entry=>[entry.entity_id,entry]));
    for (const view of [card,editor]) {
      view.setConfig({device_id:"example",entities});
      view.hass=hass;
      await view._record.promise;
    }
  }
  const label=()=>editor.form.computeLabel({name:"q3"});
  const expectTank=(label,route)=>{
    assert.equal(card.fields.tank.textContent,label);
    assert.equal(card.board.dataset.route,route);
  };
  await render([run,heat,{...estimate,disabled_by:"integration"}]);
  expectTank("Output unknown (Q3)","none");
  assert.equal(card._sources.q3,undefined);
  await render([run,heat,estimate]);
  for(const [language,on,off,unknown,source] of [
    ["en","Charging (estimated)","Idle (estimated)","Unknown (estimated)","Estimated hot-water charging"],
    ["de","Lädt (geschätzt)","Inaktiv (geschätzt)","Unbekannt (geschätzt)","Geschätzte Warmwasserladung"],
    ["fr","En charge (estimation)","Au repos (estimation)","Inconnu (estimation)","Charge estimée du ballon"],
  ]){
    hass.language=language;
    for(const [reading,active,text,route] of [
      [state("on"),"off",on,"tank"],[state("off"),"on",off,"heat"],
      [state("on"),"on",on,"none"],[state("unavailable"),"off",unknown,"none"],
      [state("on",{restored:true}),"off",unknown,"none"],
    ]){
      hass.states[estimate.entity_id]=reading;
      hass.states[heat.entity_id]=state(active);
      card.hass=hass;editor.hass=hass;
      expectTank(text,route);
      assert.equal(label(),source);
      assert.equal(card.fields.tank.dataset.entity,estimate.entity_id);
    }
  }
  hass.language="en";
  hass.states[estimate.entity_id]=state("on");
  for(const signals of [[estimate,q3],[q3,estimate]]){
    await render([run,heat,...signals]);
    expectTank("Output unknown (Q3)","none");
    assert.equal(card.fields.tank.dataset.entity,q3.entity_id);
    assert.equal(label(),"DHW output Q3");
  }
  hass.states[q3.entity_id]=state("off");
  card.hass=hass;expectTank("Output off (Q3)","none");
  await render([run,heat,estimate,q3],{q3:estimate.entity_id});
  expectTank("Charging (estimated)","tank");
  await render([run,heat,q3,{...estimate,device_id:"other",translation_key:"dhw_charging"}],{q3:estimate.entity_id});
  expectTank("Charging (estimated)","tank");
  await render([run,heat,q3,{...estimate,device_id:"other",translation_key:"dhw_charging"}]);
  expectTank("Output off (Q3)","none");
  await render([run,heat,estimate],{q3:"binary_sensor.custom"});
  expectTank("Output unknown (Q3)","none");
});
test("readings without a matching entity turn invisible while mapped ones stay visible",async()=>{
  const card=makeCard();
  // A Galevo-like device: flow and circuit temperatures exist, the heat-pump
  // return temperature and flow setpoint do not.
  const keys=["heat_pump_flow_temperature","heating_circuit_flow_temperature","heating_circuit_flow_setpoint_temperature","outside_temperature","dhw_current_temperature","heat_pump_running","heat_pump_mode"];
  const registry=Object.fromEntries(keys.map(key=>{
    const domain=key==="heat_pump_running"?"binary_sensor":"sensor";
    const id=domain+"."+key;
    return [id,{entity_id:id,unique_id:"example_"+key,platform:"elco_aerotop",device_id:"example"}];
  }));
  const hass={entities:registry,states:{"sensor.heating_circuit_flow_temperature":state("unavailable")},connection:{connected:true},callWS:async()=>registry};
  card.fields={};
  card.visibility=[
    mockVisibilityElement({source:"supply"}),mockVisibilityElement({source:"returnTemp"}),mockVisibilityElement({source:"wpTarget",option:"targets"}),
    mockVisibilityElement({option:"spread"}),mockVisibilityElement({option:"showOutdoor",source:"outside"}),mockVisibilityElement({source:"circuit"}),
  ];
  card.setConfig({device_id:"example"});card.hass=hass;
  await card._record.promise;
  const byKey=Object.fromEntries(card.visibility.map(el=>[el.dataset.source||el.dataset.option,el]));
  // Unassigned readings turn invisible but keep their layout space.
  assert.equal(byKey.returnTemp.hidden,false);
  assert.equal(byKey.returnTemp.classList.contains("sourceless"),true);
  assert.equal(byKey.wpTarget.classList.contains("sourceless"),true);
  // Mapped readings stay fully visible.
  assert.equal(byKey.supply.classList.contains("sourceless"),false);
  assert.equal(byKey.outside.classList.contains("sourceless"),false);
  assert.equal(byKey.circuit.classList.contains("sourceless"),false);
  // The temperature difference hides when either side is unassigned.
  assert.equal(byKey.spread.hidden,true);
});
test("legacy circuit placeholders, confirmed outages and editor overrides",async()=>{
  const card=makeCard();
  const target="sensor.original_target";
  const row={entity_id:target,unique_id:"example_heating_circuit_flow_setpoint_temperature",
    platform:"elco_aerotop",device_id:"example"};
  const registry={[target]:row};
  const hass={entities:registry,states:{},connection:{connected:true},callWS:async()=>registry};
  const targetRow=mockVisibilityElement({source:"hkTarget",option:"targets"});
  card.visibility=[targetRow];
  card.setConfig({device_id:"example"});card.hass=hass;
  await card._record.promise;
  const blank=()=>targetRow.classList.contains("sourceless");
  assert.equal(blank(),true);
  hass.states[target]=state("unavailable",{restored:true});card.hass=hass;
  assert.equal(blank(),true);
  const editor=Object.create(api.ElcoHeatPumpEditor.prototype);
  Object.assign(editor,{form:{},_config:card._config,_sourceDevice:"example",_zone:1,_zones:[1],
    _sources:card._sources,_hass:hass});
  editor.draw("");
  assert.equal(editor.form.computeHelper({name:"hkTarget"}),"No automatic match");
  card.setConfig({device_id:"example",entities:{hkTarget:target}});
  assert.equal(blank(),false);
  editor._sources=card._sources;editor.draw("");
  assert.match(editor.form.computeHelper({name:"hkTarget"}),/original_target · N\/A/);
  card.setConfig({device_id:"example",entities:{hkTarget:target},show_targets:false});
  assert.equal(targetRow.hidden,true);
  card.setConfig({device_id:"example"});
  assert.equal(blank(),true);
  for(const sample of [state("41"),state("unknown"),state("unavailable"),
    state("unavailable",{restored:true,elco_circuit_item_confirmed:true})]){
    hass.states[target]=sample;card.hass=hass;
    assert.equal(blank(),false);
  }
});

test("device selection and scoped batched discovery are shared by card and editor",async()=>{
  let count=0;const device="test-device";
  const entry={entity_id:"sensor.example",platform:"elco_aerotop",device_id:device,unique_id:"example_outside_temperature"};
  const hass={entities:{"sensor.example":entry},connection:{},callWS:async ({entity_ids})=>{
    count++;assert.deepEqual([...entity_ids],["sensor.example"]);return {"sensor.example":entry};
  }};
  assert.equal(api.selectedDevice(hass,{}),device);
  const a=api.registryFor(hass,device);assert.equal(a,api.registryFor(hass,device));await a.promise;
  assert.equal(a.rows.length,1);assert.equal(count,1);
  hass.entities={...hass.entities,another:{...entry,entity_id:"sensor.other",device_id:"other"}};
  assert.equal(api.selectedDevice(hass,{}),"");assert.equal(api.selectedDevice(hass,{device_id:device}),device);
});

test("Sections offers adaptive width or one section, with a single fixed-height fallback for each",()=>{
  const grid=api.ElcoHeatPumpCard.prototype.getGridOptions;
  for(const [grid_options,height] of [[undefined,8],[{columns:"full",rows:1},8],[{columns:12},5],[{columns:15,rows:1},5]]){
    const options=grid.call({_config:{grid_options}});
    assert.equal(options.columns,"full");assert.equal(options.rows,"auto");
    assert.equal(options.min_columns,12);assert.equal(options.max_columns,12);
    assert.equal(options.min_rows,height);assert.equal(options.max_rows,height);
  }
});

test("native editor groups every display option once and preserves existing settings on edits",()=>{
  const editor=Object.create(api.ElcoHeatPumpEditor.prototype);
  const config={...api.OPTIONS,palette:"dark",pump_symbol:"clean_horizon",layout:"justHeat",show_delta:false,
    show_refresh:true,device_id:"sample",zone:2,entities:{circuit:"sensor.custom",supply:"sensor.pump",freshness:"sensor.time"},stale_minutes:90};
  Object.assign(editor,{form:{},_config:config,_sourceDevice:"sample",_zone:2,_zones:[1,2],_sources:{},
    _hass:{language:"en",states:{}}});
  editor.draw("");
  const form=editor.form, schema=form.schema;
  assert.equal(form.computeHelper({name:"device_id"}),"");
  assert.match(form.computeHelper({name:"mode"}),/^Optional/);
  editor._sources={mode:{id:"sensor.pump_mode"}};
  editor.draw("");
  assert.equal(form.computeHelper({name:"device_id"}),"");
  assert.match(form.computeHelper({name:"mode"}),/sensor\.pump_mode/);
  for(const [notice,helper] of [["choose","Select an ELCO device in the card editor."],["missingDevice","The selected device is unavailable."],["registryError","Could not load entity mappings."],["loading",""]]){
    editor.draw(notice);
    assert.equal(form.computeHelper({name:"device_id"}),helper);
  }
  editor._sources={};
  assert.deepEqual(Array.from(schema,f=>f.name),["device_id","zone","layout","appearance","headerControls","visibleReadings","readings","activity","meters"]);
  assert.equal(schema[0].selector.device.filter.integration,"elco_aerotop");
  const groups=schema.slice(3);
  assert.ok(groups.every(panel=>panel.type==="expandable" && panel.flatten));
  const names=panel=>Array.from(panel.schema,f=>f.name);
  assert.deepEqual(names(groups[0]),["palette","density","pump_symbol","show_route","animate"]);
  assert.deepEqual(names(groups[1]),["show_outdoor","show_updated","show_refresh","show_enlarge"]);
  assert.deepEqual(names(groups[2]),["show_targets","show_delta","show_maintenance"]);
  assert.ok([...groups[0].schema.slice(3),...groups[1].schema,...groups[2].schema].every(f=>f.selector.boolean));
  assert.equal(form.data.show_delta,false);
  assert.equal(form.data.pump_symbol,"clean_horizon");
  assert.ok(groups[3].schema[0].selector.entity.filter.domain.includes("sensor"));
  assert.equal(groups[4].schema.at(-1).name,"stale_minutes");
  assert.deepEqual(names(groups[5]),["meterPower","meterEnergy"]);
  assert.equal(groups[5].schema[0].selector.entity.filter.device_class,"power");
  assert.equal(groups[5].schema[1].selector.entity.filter.device_class,"energy");
  editor.draw("");assert.equal(form.schema,schema);
  editor._hass.language="de";editor.draw("");
  assert.equal(form.computeLabel(form.schema[3]),"Diagrammdarstellung");
  assert.equal(form.computeLabel(form.schema[5]),"Messwerte und Wartung");
  editor._hass.language="fr-CH";editor.draw("missingDevice");
  assert.equal(form.computeLabel(form.schema[3]),"Aspect du schéma");
  assert.equal(form.computeHelper({name:"device_id"}),"L’appareil sélectionné est indisponible.");
  let saved;
  editor.setConfig=value=>{saved=value};
  editor.dispatchEvent=()=>{};
  const edit=changes=>editor.changed({stopPropagation(){},detail:{value:{...form.data,...changes}}});
  edit({meterPower:"sensor.external_power",meterEnergy:"sensor.external_energy"});
  assert.equal(saved.entities.meterPower,"sensor.external_power");
  assert.equal(saved.entities.meterEnergy,"sensor.external_energy");
  edit({meterPower:"sensor.external_power",device_id:"other"});
  assert.equal(saved.entities,undefined);
  edit({show_maintenance:false});
  assert.equal(saved.show_maintenance,false);assert.equal(saved.show_delta,false);assert.equal(saved.show_refresh,true);
  assert.equal(saved.layout,"justHeat");assert.equal(saved.pump_symbol,"clean_horizon");assert.equal(saved.palette,"dark");
  assert.deepEqual({...saved.entities},config.entities);assert.equal(saved.stale_minutes,90);
  edit({layout:"justTank"});assert.equal(saved.layout,"justTank");assert.equal(saved.zone,2);
  edit({zone:"1"});assert.equal(saved.zone,1);assert.equal(saved.entities.circuit,undefined);assert.equal(saved.entities.supply,"sensor.pump");
  edit({device_id:"other"});assert.equal(saved.entities,undefined);assert.equal(saved.zone,undefined);
  edit({freshness:undefined});assert.equal(saved.entities.freshness,undefined);assert.equal(saved.stale_minutes,undefined);
  editor._zones=[2];editor._config={...api.OPTIONS};editor.draw("");
  assert.equal(form.schema.some(f=>f.name==="zone"),false);
  assert.equal(form.schema.find(f=>f.name==="activity").schema.some(f=>f.name==="stale_minutes"),false);
  edit({animate:false});assert.equal(saved.device_id,undefined);assert.equal(saved.zone,undefined);
});

function makeCard(){
  const card=Object.create(api.ElcoHeatPumpCard.prototype);
  const svg={style:{},setAttribute(){},removeAttribute(){}};
  Object.assign(card,{
    isConnected:true,dataset:{},style:{},toggleAttribute(){},
    stage:{dataset:{},toggleAttribute(){}},notice:{},
    board:{dataset:{},classList:{toggle(){}},querySelector:()=>svg,append(){}},
    labels:[],visibility:["header","updated","refresh","showOutdoor"].map(option=>mockVisibilityElement({option})),fields:{},branches:[],
    controls:[],shadowRoot:{getElementById:()=>({append(){}})},dialog:{open:false},nativeDialog:{},
    maintenanceButton:{toggleAttribute(){}},nativeMaintenance:{},fallbackMaintenance:{open:false},maintenanceFields:[],
    fallbackDialog:{setAttribute(){},querySelector:()=>svg},
    expandButton:{setAttribute(){},querySelector:()=>svg},updateTime:{},missingTime:{},refreshButton:{setAttribute(){}},
  });
  return card;
}

test("the pump layout counts configured meter rows independently of sample availability",async()=>{
  const card=makeCard();
  const registry={};
  for(const key of ["heat_pump_flow_temperature","heat_pump_return_temperature","maintenance_code_1"]){
    const id="sensor."+key;
    registry[id]={entity_id:id,unique_id:"example_"+key,platform:"elco_aerotop",device_id:"example"};
  }
  const hass={entities:registry,states:{},connection:{connected:true},callWS:async()=>registry};
  const options=["meterPower","meterEnergy","spread","maintenance"];
  card.visibility=options.map(option=>mockVisibilityElement({option}));
  card.setConfig({device_id:"example"});card.hass=hass;
  await card._record.promise;
  for(let mask=0;mask<16;mask++){
    const enabled=options.map((_,i)=>Boolean(mask&(1<<i)));
    const [power,energy,show_delta,show_maintenance]=enabled;
    const entities={meterPower:power?"sensor.watts":"",meterEnergy:energy?"sensor.total":null};
    card.setConfig({device_id:"example",entities,show_delta,show_maintenance});
    for(const states of [{},{"sensor.watts":state("0",{device_class:"power",unit_of_measurement:"W"}),
      "sensor.total":state("46",{device_class:"energy",unit_of_measurement:"kWh"})},{"sensor.total":state("unavailable")}]){
      card.hass={...hass,states};
      assert.deepEqual(card.visibility.map(el=>!el.hidden),enabled);
      assert.equal(card.board.dataset.details,String(enabled.filter(Boolean).length));
    }
  }
  card.setConfig({device_id:"example"});
  assert.equal(card.board.dataset.details,"2");
});

test("maintenance follows the gateway, handles partial or stale readings and respects independent switches",async()=>{
  const card=makeCard();
  const ids=["maintenance_code_1","maintenance_priority_1","maintenance_code_2","maintenance_priority_2"];
  const registry=Object.fromEntries(ids.map((key,i)=>{
    const id="sensor.renamed_"+i;
    return [id,{entity_id:id,unique_id:"example_"+key,platform:"elco_aerotop",device_id:"example"}];
  }));
  const tempStates={};
  for(const [id,key] of [["sensor.flow","heat_pump_flow_temperature"],["sensor.ret","heat_pump_return_temperature"]]){
    registry[id]={entity_id:id,unique_id:"example_"+key,platform:"elco_aerotop",device_id:"example"};
    tempStates[id]={state:"30",attributes:{unit_of_measurement:"°C"}};
  }
  const hass={entities:registry,states:{...tempStates},connection:{connected:true},callWS:async()=>registry};
  const summary={dataset:{},hasAttribute:()=>false,classList:{toggle(){}}};
  card.fields={maintenanceSummary:summary};
  card.maintenanceFields=["code1","priority1","code2","priority2"].map(detail=>({dataset:{detail}}));
  card.visibility=["spread","maintenance"].map(option=>mockVisibilityElement({option}));
  card.setConfig({device_id:"example"});card.hass=hass;
  await card._record.promise;
  function update(first,second){
    hass.states=Object.fromEntries([first,"0",second,"2"].map((value,i)=>["sensor.renamed_"+i,state(value)]));
    card.hass=hass;
  }
  for(const [a,b,expected] of [
    ["0:No maintenance required","0","None required"],["0","unknown","Unknown"],
    ["unavailable","unparsed message","Unknown"],["12:Service","unknown","1 message"],
    ["0","12:Service","1 message"],["12:Service","7","2 messages"],
  ]){
    update(a,b);assert.equal(summary.textContent,expected);
  }
  assert.deepEqual(card.maintenanceFields.map(el=>el.textContent),["12:Service","0","7","2"]);
  card.hass={...hass,connection:{connected:false}};
  await card._record.promise;
  assert.equal(summary.textContent,"Offline");
  assert.deepEqual(card.maintenanceFields.map(el=>el.textContent),Array(4).fill("N/A"));
  card.hass=hass;
  for(const show_delta of [false,true])for(const show_maintenance of [false,true]){
    card.setConfig({device_id:"example",show_delta,show_maintenance});
    assert.deepEqual(card.visibility.map(el=>el.hidden),[!show_delta,!show_maintenance]);
  }
  card.setConfig({device_id:"missing"});assert.equal(card.visibility[1].hidden,true);
});

test("maintenance opens the same live table in the HA dialog or the browser fallback",()=>{
  const card=makeCard();
  card.maintenanceTable={};
  card.fallbackMaintenance.append=el=>assert.equal(el,card.maintenanceTable);
  card.fallbackMaintenance.showModal=()=>{card.fallbackMaintenance.open=true};
  card.openMaintenance();
  assert.equal(card.fallbackMaintenance.open,true);
  const get=env.customElements.get;
  try{
    env.customElements.get=name=>name==="ha-dialog";
    card.nativeMaintenance.append=el=>assert.equal(el,card.maintenanceTable);
    card.fallbackMaintenance.showModal=()=>assert.fail("native dialog is available");
    card.openMaintenance();
    assert.equal(card.nativeMaintenance.open,true);
  }finally{env.customElements.get=get}
});

test("fullscreen moves the live diagram into the dialog and restores it on exit",()=>{
  const card=makeCard(),actions=[];
  card._config={show_enlarge:true};
  card.fallbackDialog={append(el){assert.equal(el,card.stage);actions.push("move in")},showModal(){actions.push("open")},
    close(){actions.push("close")}};
  card.nativeDialog.before=el=>{assert.equal(el,card.stage);actions.push("move out")};
  card.expandButton.focus=()=>actions.push("focus");
  card.setExpanded(true);card.setExpanded(false);
  assert.deepEqual(actions,["move in","open","close","move out","focus"]);
  const get=env.customElements.get;
  try{
    env.customElements.get=()=>true;
    card.nativeDialog.append=el=>assert.equal(el,card.stage);
    card.setExpanded(true);assert.equal(card.nativeDialog.open,true);
    card.setExpanded(false);assert.equal(card.nativeDialog.open,false);
    assert.deepEqual(actions.slice(-2),["move out","focus"]);
  }finally{env.customElements.get=get}
});

test("a theme-only HA update repaints the same Automatic card",()=>{
  const card=makeCard();
  const hass={states:{},entities:{},language:"en"};
  card.setConfig({palette:"automatic"});
  for(const [darkMode,expected] of [[false,"light"],[true,"dark"],[false,"light"]]){
    card.hass={...hass,themes:{darkMode}};
    assert.equal(card.dataset.palette,expected);
    assert.equal(card.style.colorScheme,expected);
  }
});

test("the selected symbol follows the card across layouts, themes, density and run state",()=>{
  const card=makeCard();
  const {hass,sources}=fixture();
  const base={entities:Object.fromEntries(Object.entries(sources).map(([role,entry])=>[role,entry.id]))};
  const classes=new Map();
  card.board.classList.toggle=(name,value)=>classes.set(name,value);
  for(const palette of ["original","automatic","light","dark"])for(const darkMode of [false,true]){
    card.hass={...hass,themes:{darkMode}};
    for(const layout of ["full","justHeat","justTank"])for(const density of ["standard","compact"]){
      for(const pump_symbol of ["fan","clean_horizon"])for(const animate of [false,true]){
        card.setConfig({...base,layout,density,palette,pump_symbol,animate});
        assert.equal(card.board.dataset.pumpSymbol,pump_symbol);
        assert.equal(card.dataset.palette,api.resolvedPalette(palette,darkMode));
        assert.equal(card.stage.dataset.view,layout);
        assert.equal(card.stage.dataset.density,density);
        assert.equal(classes.get("paused"),!animate);
        assert.equal(card.board.dataset.run,"true");
      }
    }
  }
  card.hass={...hass,states:{...hass.states,"sensor.run":state("off"),"sensor.controller":state("No request")}};
  assert.equal(card.board.dataset.run,"false");
  card.setConfig(base);
  assert.equal(card.board.dataset.pumpSymbol,"fan");
});

test("header uses the coordinator timestamp and only presses the selected gateway refresh button",async()=>{
  const card=makeCard(), device="example";
  const entries=[["sensor.sample","last_successful_update"],["button.renamed","refresh"]]
    .map(([entity_id,key])=>({entity_id,device_id:device,platform:"elco_aerotop",unique_id:"example_"+key}));
  const registry=Object.fromEntries(entries.map(e=>[e.entity_id,e]));
  const time="2026-01-03T08:18:00+00:00";
  let release; const calls=[];
  const hass={entities:registry,states:{"sensor.sample":state(time),"button.renamed":state("unknown")},
    connection:{connected:true},callWS:async()=>registry,callService:(domain,service,data,target)=>{
      calls.push([domain,service,target.entity_id]);return new Promise(resolve=>{release=resolve});
    }};
  card.setConfig({device_id:device,show_updated:true,show_refresh:true,show_outdoor:false});card.hass=hass;
  await card._record.promise;
  assert.equal(card.updateTime.datetime,time);
  assert.equal(card.refreshButton.disabled,false);
  assert.deepEqual(card.visibility.map(el=>el.hidden),[false,false,false,true]);
  const pending=card.refresh();await card.refresh();
  assert.deepEqual(calls,[["button","press","button.renamed"]]);assert.equal(card.refreshButton.disabled,true);
  release();await pending;assert.equal(card.refreshButton.disabled,false);assert.equal(card.updateTime.datetime,time);
  hass.states={"sensor.sample":state("unknown"),"button.renamed":state("unavailable")};card.hass=hass;
  assert.equal(card.missingTime.hidden,false);assert.equal(card.refreshButton.disabled,true);
  await card.refresh();assert.equal(calls.length,1);
  card.setConfig({device_id:device,show_outdoor:false});
  assert.deepEqual(card.visibility.map(el=>el.hidden),[true,true,true,true]);
});

test("Automatic follows the active HA mode; fixed schemes and existing settings resolve consistently",()=>{
  const card=Object.create(api.ElcoHeatPumpCard.prototype);
  for(const [saved,expected] of [[undefined,"original"],["system","light"],["light","light"],["dark","dark"],["original","original"],["automatic","automatic"]]){
    card.setConfig(saved?{palette:saved}:{});
    assert.equal(card._config.palette,expected);
    for(const darkMode of [false,true,false]){
      assert.equal(api.resolvedPalette(card._config.palette,darkMode),expected==="automatic"?(darkMode?"dark":"light"):expected);
    }
  }
});


test("underscored gateway resolves the measured primary circuit and read-only tank target", () => {
  const row = (entity_id, key) => ({entity_id, unique_id:"PLANT_ZONE_88_" + key});
  const rows = [
    row("sensor.configured", "zone_1_heating_flow_temperature"),
    row("sensor.pipe", "heating_circuit_flow_temperature"),
    row("sensor.tank_target", "dhw_target_temperature"),
    row("climate.renamed", "zone_2_thermostat"),
  ];
  const first = api.resolveSources(rows, {}, 1);
  assert.equal(first.circuit?.id, "sensor.pipe");
  assert.equal(first.waterTarget?.id, "sensor.tank_target");
  const controls = [row("number.comfort", "dhw_comfort_temperature"), row("water_heater.dhw", "domestic_hot_water")];
  assert.equal(api.resolveSources([...rows, ...controls], {}, 1).waterTarget.id, "sensor.tank_target");
  assert.equal(api.resolveSources(controls, {}, 1).waterTarget.id, "number.comfort");
  assert.equal(api.resolveSources(controls.slice(1), {}, 1).waterTarget.attr, "temperature");
  assert.equal(api.resolveSources(rows, {entities:{waterTarget:"sensor.manual_target"}}, 1).waterTarget.id, "sensor.manual_target");
  assert.equal(api.resolveSources(rows.slice(0, 1), {}, 1).circuit, undefined);
  const second = api.resolveSources(rows, {}, 2);
  assert.equal(second.thermostat?.id, "climate.renamed");
  assert.equal(second.circuit, undefined);
  assert.equal(api.resolveSources(rows, {entities:{circuit:"sensor.manual"}}, 2).circuit.id, "sensor.manual");
});

function priorityFixture(){
  const now=Date.now(),rows=[],hass={states:{},connection:{connected:true}};
  const add=(id,key,value)=>{
    rows.push({entity_id:id,unique_id:"TEST_"+key,platform:"elco_aerotop",device_id:"example"});
    hass.states[id]=state(value);
  };
  add("binary_sensor.pump","heat_pump_running","on");
  add("binary_sensor.zone","zone_1_heating_active","on");
  add("binary_sensor.tank","dhw_charging","on");
  add("binary_sensor.online","gateway_online","on");
  add("binary_sensor.cool","zone_1_cooling_active","off");
  add("binary_sensor.fault","controller_error","off");
  add("sensor.mode","heat_pump_mode","heating");
  add("sensor.last","last_successful_update",new Date(now).toISOString());
  const read=(cfg={},at=now)=>api.operation(hass,api.resolveSources(rows,cfg,1),cfg,at);
  hass.entities=Object.fromEntries(rows.map(row=>[row.entity_id,row]));
  hass.callWS=async()=>hass.entities;
  return {now,rows,hass,add,read};
}

test("effective tank target wins by capability, never by temperature or registry order",()=>{
  const {rows,add,hass}=priorityFixture();
  add("sensor.stored","dhw_target_temperature","53");
  const source=(cfg={})=>api.resolveSources(rows,cfg,1).waterTarget;
  assert.equal(source().id,"sensor.stored");
  add("sensor.current","dhw_effective_target_temperature","40");
  for(const order of [rows,rows.slice().reverse()]){
    const target=api.resolveSources(order,{},1).waterTarget;
    assert.equal(target.id,"sensor.current");
    hass.states[target.id]=state("40",{unit_of_measurement:"°C"});
    assert.equal(api.temperature(hass,target),40);
    hass.states[target.id]=state("unavailable");
    assert.equal(api.temperature(hass,source()),null);
  }
  assert.equal(source({entities:{waterTarget:"sensor.stored"}}).id,"sensor.stored");
  assert.equal(source({entities:{waterTarget:""}}).id,"sensor.current");
});

test("tank priority only resolves simultaneous signals and leaves both readings unchanged",()=>{
  const {read,hass,now}=priorityFixture();
  const cfg={dhw_priority:true};
  assert.equal(read().route,"none");
  for(const value of [false,null,1,"true"])assert.equal(read({dhw_priority:value}).route,"none");
  const result=read(cfg);
  assert.equal(result.route,"tank");
  assert.equal(result.heat,true);
  assert.equal(result.q3,true);
  assert.equal(read({...cfg,layout:"justHeat"}).route,"none");
  assert.equal(read({...cfg,layout:"justTank"}).route,"tank");
  assert.equal(read({...cfg,show_route:false}).route,"none");
  assert.equal(read(cfg,now+150*60000).route,"tank");
  assert.equal(read(cfg,now+150*60000+1).route,"none");
  assert.equal(read({...cfg,stale_minutes:5},now+300001).route,"none");
  assert.equal(read(cfg,now-1).route,"none");
  hass.states["binary_sensor.tank"]=state("off");
  assert.equal(read(cfg).route,"heat");
  hass.states["binary_sensor.zone"]=state("off");
  hass.states["binary_sensor.tank"]=state("on");
  assert.equal(read().route,"tank");
});

test("priority fails closed on faults, missing data, restored states or untrusted mappings",()=>{
  const {read,hass,add}=priorityFixture();
  const cfg={dhw_priority:true};
  for(const [id,bad] of Object.entries({
    "sensor.mode":["defrost","cooling","soft_fail_mode","system_fail","standby","opaque"],
    "binary_sensor.online":["off"], "binary_sensor.cool":["on"], "binary_sensor.pump":["off"],
    "binary_sensor.zone":[], "binary_sensor.fault":["on"], "binary_sensor.tank":[],
    "sensor.last":["invalid","0","1970-01-01T00:00:00Z"]
  })){
    const before=hass.states[id];
    for(const value of [...bad,"unknown","unavailable"]){
      hass.states[id]=state(value);
      assert.equal(read(cfg).route,"none",id+" "+value);
    }
    hass.states[id]=state(before.state,{restored:true});
    assert.equal(read(cfg).route,"none",id+" restored");
    delete hass.states[id];
    assert.equal(read(cfg).route,"none",id+" absent");
    hass.states[id]=before;
  }
  hass.connection.connected=false;
  assert.equal(read(cfg).route,"none");
  hass.connection.connected=true;
  hass.states["binary_sensor.other"]=state("on");
  for(const role of ["q3","run","heat","online"]){
    assert.equal(read({...cfg,entities:{[role]:"binary_sensor.other"}}).route,"none");
  }
  assert.equal(read({...cfg,entities:{freshness:"sensor.missing"}}).route,"none");
  add("binary_sensor.actual","dhw_output_active","on");
  assert.equal(read(cfg).route,"none");
  assert.equal(read({...cfg,entities:{q3:"binary_sensor.tank"}}).route,"none");
  hass.states["binary_sensor.actual"]=state("unavailable");
  assert.equal(read(cfg).route,"none");
  hass.states["binary_sensor.actual"]=state("off");
  assert.equal(read(cfg).route,"heat");
});

test("priority editor appears only on a capable device and clears when switching devices",async()=>{
  const {hass}=priorityFixture();
  const editor=Object.create(api.ElcoHeatPumpEditor.prototype);
  let saved;
  Object.assign(editor,{form:{},isConnected:true,dispatchEvent:event=>{saved=event.detail.config}});
  editor.setConfig({device_id:"example"});
  editor.hass=hass;
  await editor._record.promise;
  const visible=()=>editor.form.schema.find(f=>f.name==="appearance").schema.some(f=>f.name==="dhw_priority");
  assert.equal(visible(),true);
  assert.equal(editor.form.data.dhw_priority,false);
  for(const language of ["en","de","fr"]){
    editor.hass={...hass,language};
    assert.notEqual(editor.form.computeLabel({name:"dhw_priority"}),"dhw_priority");
    assert.ok(editor.form.computeHelper({name:"dhw_priority"}).length>20);
  }
  const change=fields=>editor.changed({stopPropagation(){},detail:{value:{...editor.form.data,...fields}}});
  change({dhw_priority:true});
  assert.equal(saved.dhw_priority,true);
  change({device_id:"another"});
  assert.equal(saved.dhw_priority,undefined);
  assert.equal(visible(),false);
});

test("priority arrow expires without another HA event, even when the header is hidden",async()=>{
  const {hass,now}=priorityFixture();
  const card=makeCard();
  let callback,delay;
  env.setTimeout=(fn,ms)=>{callback=fn;delay=ms;return 0};
  env.Date=class extends Date {static now(){return now}};
  try{
    card.setConfig({device_id:"example",dhw_priority:true,show_updated:false});
    card.hass=hass;
    await card._record.promise;
    assert.equal(card.board.dataset.route,"tank");
    assert.equal(delay,150*60000+1);
    env.Date.now=()=>now+delay;
    callback();
    assert.equal(card.board.dataset.route,"none");
  }finally{
    env.Date=Date;
    env.setTimeout=setTimeout;
  }
});
