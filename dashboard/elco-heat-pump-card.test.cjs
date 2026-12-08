const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../custom_components/elco_aerotop/frontend/elco-heat-pump-card.js"), "utf8");
const env = {
  clearTimeout, setTimeout,
  document: { createElement: () => ({content:{querySelector:()=>({textContent:""})}}) },
  HTMLElement: class {}, customElements:{get:()=>null,define(){}},window:{},
};
const api = vm.runInNewContext(source + "\n;({operation, resolveSources, temperature, numberFormat, zoneList, registryFor, selectedDevice, resolvedPalette, ElcoHeatPumpCard, ElcoHeatPumpEditor, OPTIONS})", env);
const state = (value, attributes={}) => ({state:value,attributes});
function fixture() {
  const values = {run:"on",controller:"Compressor 1 on",heat:"on",request:"on",q3:"off",online:"on"};
  const hass = {states:{},connection:{connected:true},config:{unit_system:{temperature:"°C"}}};
  const sources = {};
  for(const [role,value] of Object.entries(values)){
    const id="sensor."+role;sources[role]={id};hass.states[id]=state(value);
  }
  return {hass,sources,read:(cfg={})=>api.operation(hass,sources,cfg,Date.now())};
}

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
  assert.equal(second.outside.id,"sensor.renamed");assert.equal(second.circuit.id,"sensor.another_loop");
  assert.equal(second.hkTarget,undefined);assert.equal(second.heat.attr,"hvac_action");
  assert.equal(second.roomTarget.attr,"temperature");assert.equal(second.water.attr,"current_temperature");
  assert.equal(second.thermostat.id,"climate.second");
  assert.equal(second.waterHeater.id,"water_heater.tank");
  assert.equal(api.resolveSources(rows,{},1).thermostat,undefined);
  assert.equal(api.resolveSources(rows,{entities:{hkTarget:"sensor.manual_target"}},2).hkTarget.id,"sensor.manual_target");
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

test("editor uses native peer panels, typed selectors, conditional fields and stable form instances",()=>{
  const forms=Object.fromEntries(["equipment","display","readings","activity"].map(key=>[key,{}]));
  const context={forms,_config:{...api.OPTIONS},_hass:{language:"en",states:{}},_zone:1,_zones:[1],_sources:{}};
  const draw=()=>api.ElcoHeatPumpEditor.prototype.draw.call(context,"");
  draw();
  assert.equal(forms.equipment.schema[0].selector.device.filter.integration,"elco_aerotop");
  assert.equal(forms.equipment.schema.length,1);
  for(const name of ["display","readings","activity"]){
    const [panel]=forms[name].schema;
    assert.equal(panel.type,"expandable");assert.equal(panel.flatten,true);
    assert.equal(panel.schema.some(field=>field.type==="expandable"),false);
  }
  const filters=forms.readings.schema[0].schema[0].selector.entity.filter;
  const palettes=forms.display.schema[0].schema[1].schema[0].selector.select.options;
  assert.deepEqual(Array.from(palettes,option=>option.value),["original","automatic","light","dark"]);
  assert.equal(palettes.find(option=>option.value==="automatic").label,"Automatic");
  const symbol=()=>forms.display.schema[0].schema.find(field=>field.name==="pump_symbol");
  assert.equal(symbol().required,true);
  assert.equal(forms.display.data.pump_symbol,"fan");
  assert.deepEqual(Array.from(symbol().selector.select.options,o=>o.value),["fan","clean_horizon"]);
  assert.ok(filters.domain.includes("sensor"));
  const oldSchema=forms.display.schema;
  const enlarge=forms.display.schema[0].schema.find(field=>field.name==="show_enlarge");
  assert.ok(enlarge.selector.boolean);
  assert.equal(forms.display.data.show_enlarge,true);
  assert.equal(forms.display.computeLabel(enlarge),"Show enlarge button");
  draw();assert.equal(oldSchema,forms.display.schema);
  assert.equal(forms.activity.schema[0].schema.some(field=>field.name==="stale_minutes"),false);
  context._config.entities={freshness:"sensor.sample_time"};context._zones=[1,2];
  context._hass.language="de";draw();
  assert.equal(forms.activity.schema[0].schema.at(-1).name,"stale_minutes");
  assert.equal(forms.equipment.schema[1].name,"zone");
  assert.equal(forms.display.computeLabel(forms.display.schema[0]),"Anzeige");
  assert.equal(forms.display.computeLabel(symbol()),"Wärmepumpensymbol");
  assert.equal(forms.display.computeLabel(enlarge),"Vergrößern-Schaltfläche anzeigen");
  assert.equal(forms.display.schema[0].schema[1].schema[0].selector.select.options.find(option=>option.value==="automatic").label,"Automatisch");
});

function makeCard(){
  const card=Object.create(api.ElcoHeatPumpCard.prototype);
  const svg={style:{},setAttribute(){},removeAttribute(){}};
  Object.assign(card,{
    isConnected:true,dataset:{},style:{},toggleAttribute(){},
    stage:{dataset:{},toggleAttribute(){}},notice:{},
    board:{dataset:{},classList:{toggle(){}},querySelector:()=>svg,append(){}},
    labels:[],visibility:["header","updated","refresh","showOutdoor"].map(option=>({dataset:{option}})),fields:{},branches:[],
    controls:[],shadowRoot:{getElementById:()=>({append(){}})},dialog:{open:false},nativeDialog:{},
    fallbackDialog:{setAttribute(){},querySelector:()=>svg},
    expandButton:{setAttribute(){},querySelector:()=>svg},updateTime:{},missingTime:{},refreshButton:{setAttribute(){}},
  });
  return card;
}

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
