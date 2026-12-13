// ELCO heat pump dashboard card. Self-contained Home Assistant frontend module.
const TYPE = "elco-heat-pump-card";
const template = document.createElement("template");
template.innerHTML = `<style>
:host{display:block;color:var(--elco-ui-ink,#f1f5f6);font-family:var(--ha-font-family-body,Roboto,Arial,sans-serif);line-height:1.35}
*{box-sizing:border-box}
.stage{container:preview / inline-size;max-width:100%}
/* In a fixed Sections slot, reserve the measured header and notice and scale the
   920:500 diagram together with its labels. Auto-height cards use their full width. */
.stage[data-fixed-rows]{
  --slot-height:calc(var(--row-size, 1000) * (var(--row-height,56px) + var(--row-gap,8px)) - var(--row-gap,8px));
  width:min(100%,max(1px,calc((var(--slot-height) - var(--header-height,0px) - var(--notice-height,0px) - 2px) / .54)));
  margin-inline:auto
}
h3{color:var(--elco-ui-ink,#f1f5f6)}
.card{--card-inset:2.7cqw;display:grid;grid-template-columns:minmax(0,1fr);row-gap:var(--card-inset);background-color:var(--elco-ui-panel,#172832);padding:0 var(--card-inset) var(--card-inset)}
.card-readings{display:flex;flex-wrap:wrap;align-items:center;--action-gap:4px;gap:2px var(--action-gap);padding:var(--ha-space-3,12px) 0 6px;border-bottom:1px solid var(--elco-header-line,var(--elco-ui-line,#50636a));color:var(--elco-header-ink,var(--elco-ui-muted,#bacbd1))}
.card-readings{container-type:inline-size;position:relative}
.card-readings:has(>.fullscreen-button:not([hidden]))::after{content:"";font-size:var(--detail);flex:0 0 calc(max(12px,.875em) + .875em + .083333em);height:0}
.expanded-view .stage{width:100%;margin:auto}
dialog.expanded-view{width:min(95vw,1024px);max-height:90dvh;padding:0;border:0;border-radius:var(--ha-card-border-radius,12px);background:var(--card-background-color,Canvas);color:var(--primary-text-color,CanvasText)}
dialog.expanded-view header{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:12px;padding:8px 16px;background:inherit}
dialog.expanded-view header button{font:inherit;font-size:24px;color:inherit;background:transparent;border:0;cursor:pointer;width:44px;height:44px}
.fullscreen-button{border:0;background:transparent;color:inherit;cursor:pointer;display:inline-grid;place-items:center;padding:0;min-width:24px;min-height:24px}
.fullscreen-button svg{width:1em;height:1em;stroke:currentColor;fill:none;stroke-width:2}
.fullscreen-button{font-size:var(--detail);border-radius:50%}
.card-readings>.fullscreen-button{position:absolute;inset-inline-end:0;margin:0;inline-size:1.75em;padding:0;align-self:center}
.card-readings>.fullscreen-button svg{display:block;max-inline-size:100%}
.outside[hidden]+.fullscreen-button{margin-inline-start:auto}
.board>.fullscreen-button{position:absolute;top:6%;left:29%;color:var(--elco-ui-muted)}
.control-heading{font:inherit;letter-spacing:inherit;color:inherit;background:none;border:0;padding:0;text-align:start}
.control-heading:disabled{opacity:1}
.control-heading[data-entity]::after,.maintenance-row .summary::after{content:"";display:inline-block;width:.27em;height:.27em;border:solid var(--elco-ui-muted);border-width:.09em .09em 0 0;transform:translateY(-.1em) rotate(45deg);margin-inline-start:.3em}
.card-readings .outside{margin-inline-start:auto;white-space:nowrap}
.card-readings :is(.update-time,ha-relative-time,.refresh){font:inherit;color:inherit}
.update-controls{display:inline-flex;align-items:center;gap:var(--action-gap);max-width:100%}
.update-controls:has(>[hidden]+[hidden]){display:none}
.refresh{appearance:none;display:inline-grid;place-items:center;position:relative;background:transparent;border:0;border-radius:50%;padding:0;inline-size:1.75em;block-size:1lh;cursor:pointer}
:is(.refresh,.fullscreen-button)::before{content:"";position:absolute;inset:-5px 0;border-radius:inherit}
:is(.refresh,.fullscreen-button):hover:enabled::after{
  content:"";position:absolute;top:50%;left:50%;transform:translate(-50%,-50%);
  width:30px;height:30px;border-radius:50%;background:currentColor;opacity:.1;pointer-events:none
}
:is(.refresh,.fullscreen-button) svg{position:relative;z-index:1}
:is(.refresh,.fullscreen-button):focus-visible{outline:2px solid currentColor}
.refresh:disabled{opacity:.55;cursor:default}
.refresh svg{width:1em;height:1em;fill:currentColor}
.refresh[aria-busy="true"] svg{animation:spin 1s linear infinite}
@media(prefers-reduced-motion:reduce){.refresh[aria-busy="true"] svg{animation:none}}
.secondary,.state,.label{color:var(--elco-ui-muted,#bacbd1)}
.board{position:relative;container-type:inline-size}
.stage{--gain:1}.stage[data-density="compact"]{--gain:.88}
.scheme{display:block;width:100%;height:auto}
.tile{fill:var(--elco-ui-tile,#293d47);stroke:var(--elco-ui-tile-edge,#40545e);stroke-width:1.5}.frame{fill:none;stroke:var(--elco-ui-ink,#f1f5f6);stroke-width:3;stroke-linejoin:round;stroke-linecap:round}
.pipe{fill:none;stroke:var(--elco-ui-idle,#61747c);stroke-width:6;stroke-linejoin:round}.direction{fill:none;stroke:var(--elco-ui-supply,#f8b47e);stroke-width:3;stroke-linecap:round;stroke-linejoin:round;filter:drop-shadow(0 1px 1px var(--elco-ui-panel,#172832)) drop-shadow(0 -1px 1px var(--elco-ui-panel,#172832))}
.direction.back{stroke:var(--elco-ui-return,#66dace)}
.board[data-route=heat] .heat-in,
.board[data-route=tank] .tank-in,
.board:is([data-route=heat],[data-route=tank]) .common-in{stroke:var(--elco-ui-supply,#f8b47e)}
.board[data-route=heat] .heat-out,
.board[data-route=tank] .tank-out,
.board:is([data-route=heat],[data-route=tank]) .common-out{stroke:var(--elco-ui-return,#66dace)}
.board[data-heat=true]{--house-stroke:url(#gradient)}
.board[data-q3=true]{--tank-stroke:url(#gradient)}
.house-coil{stroke:var(--house-stroke,var(--elco-ui-idle,#61747c))}.tank-coil{stroke:var(--tank-stroke,var(--elco-ui-idle,#61747c))}
.board[data-heat=true] .house-inlet,.board[data-q3=true] .tank-inlet{stroke:var(--elco-ui-supply,#f8b47e)}
.board[data-heat=true] .house-outlet,.board[data-q3=true] .tank-outlet{stroke:var(--elco-ui-return,#66dace)}
.arrow{visibility:hidden}.board[data-route=heat] .arrow.heat,.board[data-route=tank] .arrow.tank,.board:is([data-route=heat],[data-route=tank]) .arrow.back{visibility:visible}
@keyframes spin{to{transform:rotate(360deg)}}
.board:not([data-pump-symbol=clean_horizon]) .horizon,.board[data-pump-symbol=clean_horizon] .rotor{display:none}
/* Brighten each curve from its base to its tip, keeping its silhouette still. */
#ground-warmth stop{stop-color:var(--elco-ui-ink,#f1f5f6)}
@keyframes rising-warmth{0%,100%{stop-opacity:.5}45%{stop-opacity:1}}
@media(prefers-reduced-motion:no-preference){
  .board[data-run=true][data-pump-symbol=clean_horizon]:not(.paused) .heat-wave{stroke:url(#ground-warmth)}
  .board[data-run=true][data-pump-symbol=clean_horizon]:not(.paused) #ground-warmth stop{animation:rising-warmth 4s ease-in-out var(--warmth-delay,0s) infinite}
}
.board[data-run=true] .rotor{animation:spin 3s linear infinite}
.arrow path{animation:travel 1.5s linear infinite}.arrow.back path{animation:travelback 1.5s linear infinite}
@keyframes travel{0%{transform:translateX(-7px);opacity:0}20%,80%{opacity:1}100%{transform:translateX(15px);opacity:0}}
@keyframes travelback{0%{transform:translateX(7px);opacity:0}20%,80%{opacity:1}100%{transform:translateX(-15px);opacity:0}}
.board.paused .rotor,.board.paused .arrow path{animation-play-state:paused}
.copy{position:absolute;pointer-events:none;--heading:calc(clamp(var(--ha-font-size-l,18px),2.6cqw,var(--ha-font-size-2xl,26px)) * var(--gain));--reading:calc(3.2cqw * var(--gain));font-variant-numeric:tabular-nums}
.card{--detail:calc(max(var(--ha-font-size-s,14px),1.86cqw) * var(--gain))}
.copy h3{margin:0;font-size:var(--heading);line-height:1.08;letter-spacing:-.024em}
.state,.secondary,.label,.card-readings > span{font-size:var(--detail);line-height:1.32;font-variant-numeric:tabular-nums}.state{display:block;margin-top:.35em}
.state.active{color:var(--elco-ui-active,#95dfcf)}.state.waiting{color:var(--elco-ui-supply,#f8b47e)}.reading{font-size:var(--reading);line-height:1.12;font-weight:650;letter-spacing:-.025em;color:var(--elco-ui-reading-ink,#f2f7f8)}
.pumphead{top:8%;left:3%}.pumpnumbers{left:18.7%;width:14%;top:30%}.pumpnumbers .space{margin-top:1.2cqw}
.copy .sourceless,.card-readings .sourceless{visibility:hidden}
/* The tile has room for two detail rows below the standard drawing. Only move
   the equipment when a third or fourth row is configured. */
.board[data-details="3"] .pump-symbol{transform:translate(82px,207px)}
.board[data-details="4"] .pump-symbol{transform:translate(82px,184px)}
.board[data-details="3"] .pumpnumbers{top:25.8%}
.board[data-details="4"] .pumpnumbers{top:21%;width:15.3%}
.board[data-details="4"] .pumpnumbers .space{margin-top:.65cqw}
/* Keep row centers at y=415.5, 375.5, ... in the 920 × 500 drawing. */
.pump-details{bottom:12.9%;left:3%;width:29%;--divider-top:-.4213cqw}
.pump-details:has(.meters:not([hidden])){--divider-top:.3cqw}
.detail-row{position:relative;display:flex;align-items:center;justify-content:space-between;width:100%;height:calc(40 / 920 * 100cqw)}
.detail-row::before{content:"";position:absolute;inset-inline:var(--ink-inset,0px) 0;top:var(--divider-top);border-block-start:1px solid var(--elco-ui-line,#50636a)}
.meters .detail-row{gap:.45em;font-size:var(--detail);white-space:nowrap}
.meters .label{min-width:0;overflow:hidden;text-overflow:ellipsis}
.meters [data-field]{flex:0 1 auto;text-align:end}
.meters [data-i]{flex:0 2 auto}
.maintenance-row{background:none;border:0;padding:0;pointer-events:auto;cursor:pointer;font:inherit;text-align:start}
.maintenance-row[data-active] .summary{color:var(--elco-maintenance-ink,#ffca68);font-weight:bold}
:host([data-palette="light"]) .maintenance-row{--elco-maintenance-ink:#825300}
dialog.maintenance-details{width:min(28rem,92vw);max-height:85dvh;border:0;border-radius:var(--ha-card-border-radius,12px);padding:16px;background:var(--card-background-color,Canvas);color:var(--primary-text-color,CanvasText);font:inherit}
dialog.maintenance-details::backdrop{background:rgb(0 0 0 / 40%)}
dialog.maintenance-details header{display:flex;align-items:center;justify-content:space-between}
dialog.maintenance-details button{background:none;color:inherit;border:0;cursor:pointer;font:inherit;min-width:44px;height:44px}
.maintenance-details table{width:100%;border-collapse:collapse;color:var(--primary-text-color,CanvasText)}
.maintenance-details :is(th,td){text-align:start;vertical-align:top;padding:.5em;border-bottom:1px solid var(--divider-color,#aaa);overflow-wrap:anywhere}
.pumpdelta>.label:first-child{margin-inline:0;padding:0}
/* Leave the same inset after the return pipe as at the tile's right edge. */
.heatcopy,.tankcopy{left:67.5%;right:2.4%;transform:translateY(-50%)}
.heatcopy{top:23.9%}.tankcopy{top:68.5%}
.readblock{margin-top:1.2cqw}.secondary{display:block;margin-top:.12em}.hot{color:var(--elco-ui-hot-label,#ffb882)}.cool{color:var(--elco-ui-cool-label,#73e0d1)}
@container preview (max-width:740px){
  .copy{--heading:calc(2.6cqw * var(--gain))}
  .card{--detail:calc(1.86cqw * var(--gain))}
}

.state,.label,.secondary{overflow-wrap:break-word}.paused .arrow path{animation:none}
.stage[data-view=full] .one-branch,.stage:not([data-view=full]) .two-branches,
.stage[data-view=justHeat] .tank-only,.stage[data-view=justHeat] .tankcopy,.stage[data-view=justTank] .heat-only,.stage[data-view=justTank] .heatcopy{display:none}
.stage[data-view=justHeat] .heat-only.equipment{transform:translateY(117px)}
.stage[data-view=justTank] .tank-only.equipment{transform:translateY(-86px)}
.stage[data-view=justHeat] .heatcopy{top:47.3%}.stage[data-view=justTank] .tankcopy{top:51.3%}
[hidden]{display:none!important}
/* With no header row, the top inset takes the place of the grid gap. */
.card:has(>#top-bar[hidden]){padding-top:var(--card-inset)}
  /* The 920-unit drawing has 15 units of spare canvas above the tiles and
     14.75 below the return pipe, in addition to the 0.25-unit side edge. */
  .board{margin-block:calc(-100% * 15 / 920) calc(-100% * 14.75 / 920)}
@media(prefers-reduced-motion:reduce){.rotor,.arrow path{animation:none!important}}

.card{color:var(--elco-ui-ink,#f1f5f6)}
[data-entity]{cursor:pointer;pointer-events:auto}
[data-entity]:focus-visible{outline:2px solid currentColor;outline-offset:3px}
.notice{padding:10px 16px;color:var(--secondary-text-color);font-size:var(--ha-font-size-s,14px)}
</style><div class="stage" id="stage" data-view="full"><ha-card class="card"><div class="card-readings" id="top-bar" data-option="header">
<span class="update-controls"><span class="update-time" data-option="updated"><span data-i="updated"></span> <ha-relative-time format="short"></ha-relative-time><span class="missing-time" data-i="na"></span></span>
<button type="button" class="refresh" data-option="refresh"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17.65 6.35A7.95 7.95 0 0 0 12 4a8 8 0 1 0 7.93 9h-2.02A6 6 0 1 1 12 6c1.66 0 3.14.69 4.22 1.78L13 11h7V4z"/></svg></button></span>
<span class="outside" data-option="showOutdoor" data-source="outside"><span data-i="outside"></span> <span data-field="outside"></span></span><button type="button" class="fullscreen-button"><svg viewBox="0 0 24 24" aria-hidden="true"><path/></svg></button></div>
<div class="board" id="board">
<svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs>
<path id="blade" transform="scale(1.0024963)" d="M-5 -9C-24 -16 -26 -37 -7 -43Q6 -47 7 -39C2 -29 0 -18 3 -12Z"></path>
<g id="blades" fill="var(--elco-ui-ink,#f1f5f6)"><use href="#blade"></use><use href="#blade" transform="rotate(90)"></use><use href="#blade" transform="rotate(180)"></use><use href="#blade" transform="rotate(270)"></use><circle r="8"></circle></g>
<linearGradient id="gradient" gradientUnits="userSpaceOnUse" x1="86" y1="0" x2="24" y2="0">
  <stop stop-color="var(--elco-ui-supply,#f8b47e)"></stop>
  <stop offset=".12" stop-color="#f4b588"></stop>
  <stop offset=".5" stop-color="#c5c5c5"></stop>
  <stop offset=".88" stop-color="#6dd8cd"></stop>
  <stop offset="1" stop-color="var(--elco-ui-return,#66dace)"></stop>
</linearGradient>
</defs></svg>
<svg class="scheme" viewBox="0 0 920 500" aria-hidden="true">
<rect class="tile" x="1" y="16" width="318" height="430" rx="20"></rect><rect class="tile heat-only equipment" x="427" y="16" width="492" height="207" rx="20"></rect><rect class="tile tank-only equipment" x="427" y="239" width="492" height="207" rx="20"></rect>
<path class="two-branches pipe common-in" d="M319.75 231H360"></path><g class="two-branches branches"><path class="pipe tank-in" d="M360 231a12 12 0 0 1 12 12v62a12 12 0 0 0 12 12h79"></path><path class="pipe heat-in" d="M360 231a12 12 0 0 0 12 -12V126a12 12 0 0 1 12 -12h79"></path></g>
<g class="heat-only equipment"><g transform="translate(463 41)"><path class="frame" d="M0 67V30L54 0L108 30V107 M108 119V153Q108 156 105 156H3Q0 156 0 153V79"></path>
<g class="house-coil-shape"><path class="pipe house-inlet" d="M0 73H86a10 10 0 0 1 0 20h-.25"></path><path class="pipe house-outlet" d="M24.25 93H24a10 10 0 0 0 0 20H124"></path><path class="pipe house-coil" d="M86 93H24"></path></g></g></g>
<g class="tank-only equipment"><g transform="translate(463 264)"><rect class="frame" width="108" height="150" rx="31"></rect><g class="tank-coil-shape"><path class="pipe tank-inlet" d="M0 53H86a10 10 0 0 1 0 20h-.25"></path><path class="pipe tank-outlet" d="M24.25 73H24a10 10 0 0 0 0 20H124"></path><path class="pipe tank-coil" d="M86 73H24"></path></g></g></g>
<g class="two-branches branches"><path class="pipe tank-out" d="M587 357a12 12 0 0 1 12 12"></path><path class="pipe heat-out" d="M587 154a12 12 0 0 1 12 12v203"></path></g>
<g class="one-branch"><path class="pipe heat-in heat-only" d="M319.75 231H463"></path><path class="pipe tank-in tank-only" d="M319.75 231H463"></path><path class="pipe heat-out heat-only" d="M587 271a12 12 0 0 1 12 12v86"></path><path class="pipe tank-out tank-only" d="M587 271a12 12 0 0 1 12 12v86"></path></g>
<path class="pipe common-out" d="M599 369v101a12 12 0 0 1 -12 12H82a12 12 0 0 1 -12 -12v-23.25"></path>
<g class="pump-symbol" transform="translate(82 230)"><circle class="frame" r="53"></circle><g class="rotor"><use href="#blades"></use></g>
<g class="frame horizon"><path d="M-39 -14H39"></path>
<defs><linearGradient id="ground-warmth" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="28" y2="-1">
  <stop offset="0" style="--warmth-delay:-2s"></stop>
  <stop offset=".5" style="--warmth-delay:-1s"></stop>
  <stop offset="1"></stop>
</linearGradient></defs>
<path class="heat-wave" d="M-19 28c10 -11 -10 -17 0 -29"></path>
<path class="heat-wave" d="M0 28c10 -11 -10 -17 0 -29"></path>
<path class="heat-wave" d="M19 28c10 -11 -10 -17 0 -29"></path></g></g>
<g class="two-branches arrow heat direction" transform="translate(407 114)"><path d="m-4 -5 6 5-6 5"></path></g>
<g class="two-branches arrow tank direction" transform="translate(407 317)"><path d="m-4 -5 6 5-6 5"></path></g>
<g class="one-branch" transform="translate(407 231)"><g class="arrow heat heat-only direction"><path d="m-4 -5 6 5-6 5"></path></g><g class="arrow tank tank-only direction"><path d="m-4 -5 6 5-6 5"></path></g></g>
<g class="arrow back direction" transform="translate(346 482)"><path d="m4 -5-6 5 6 5"></path></g>
</svg>
<section class="copy pumphead"><h3 data-i="hp"></h3><span class="state" data-field="pump"></span></section>
<section class="copy pumpnumbers"><div class="label hot" data-i="flow" data-source="supply"></div><div class="reading" data-field="supply" data-source="supply"></div><span class="secondary" data-option="targets" data-field="wpTarget" data-source="wpTarget"></span><div class="label cool space" data-i="ret" data-source="returnTemp"></div><div class="reading" data-field="returnTemp" data-source="returnTemp"></div></section>
<div class="copy pump-details">
  <div class="meters" data-option="meters" hidden>
    <div class="detail-row" data-option="meterPower"><span class="label" data-i="powerLabel"></span><span class="label" data-field="meterPower"></span></div>
    <div class="detail-row" data-option="meterEnergy"><span class="label" data-i="energyLabel"></span><span class="label" data-field="meterEnergy"></span></div>
  </div>
  <div class="detail-row pumpdelta" data-option="spread"><span class="label" data-i="delta"></span><span class="label" data-field="delta"></span></div>
  <button type="button" class="detail-row maintenance-row" data-option="maintenance" aria-haspopup="dialog" hidden><span class="label" data-i="maintenance"></span><span class="label summary" data-field="maintenanceSummary"></span></button>
</div>
<section class="copy heatcopy"><h3><button type="button" class="control-heading" data-control="thermostat" data-i="hc" disabled></button></h3><span class="state" data-field="heat"></span><div class="readblock" data-source="circuit"><div class="label hot" data-i="flow"></div><div class="reading" data-field="circuit"></div></div><span class="secondary" data-option="targets" data-field="hkTarget" data-source="hkTarget"></span><span class="secondary" data-option="targets" data-field="roomTarget" data-source="roomTarget"></span></section>
<section class="copy tankcopy"><h3><button type="button" class="control-heading" data-control="waterHeater" data-i="dhw" disabled></button></h3><span class="state" data-field="tank"></span><div class="readblock" data-source="water"><div class="reading" data-field="water"></div></div><span class="secondary" data-option="targets" data-field="waterTarget" data-source="waterTarget"></span></section>
</div>
</ha-card>
<ha-dialog class="maintenance-details"></ha-dialog>
<dialog class="maintenance-details" aria-labelledby="maintenance-title"><header><strong id="maintenance-title" data-i="maintenance"></strong><form method="dialog"><button type="submit" data-i="close"></button></form></header>
<table><thead><tr><th scope="col" data-i="message"></th><th scope="col" data-i="code"></th><th scope="col" data-i="priority"></th></tr></thead><tbody>
<tr><th scope="row">1</th><td data-detail="code1"></td><td data-detail="priority1"></td></tr>
<tr><th scope="row">2</th><td data-detail="code2"></td><td data-detail="priority2"></td></tr>
</tbody></table></dialog></div>
<ha-dialog class="expanded-view" width="large"></ha-dialog><dialog class="expanded-view"><header><button type="button" autofocus>×</button><strong></strong></header></dialog><div class="notice" role="status" hidden></div>`;

const OPTIONS = Object.freeze({
  layout: "full", palette: "original", density: "standard", pump_symbol:"fan", show_outdoor: true,
  show_updated: false, show_refresh: false, show_enlarge: true,
  show_targets: true, show_delta: true, show_maintenance: true, animate: true, show_route: true, dhw_priority: false,
});
// Keep catalogs together in the single dashboard resource served by Home Assistant.
const CARD_MESSAGES = {
  en: {
    zone: "Heating circuit",
    appearance: "Diagram appearance",
    headerControls: "Header and controls",
    visibleReadings: "Readings and maintenance",
    meters: "External electricity meter",
    meterPower: "Electrical power",
    meterEnergy: "Meter reading",
    powerLabel: "Power",
    energyLabel: "Meter reading",
    shortEnergyLabel: "Meter",
    meterHelp: "Choose the heat pump’s own power or energy sensor. The readings are independent of Remocon and keep their original units.",
    mapHelp: "The card matches entities automatically. Clear a selection to restore the automatic match.",
    choose: "Select an ELCO device in the card editor.",
    missingDevice: "The selected device is unavailable.",
    loading: "Matching entities…",
    registryError: "Could not load entity mappings.",
    noSource: "No matching entity",
    auto: "Automatic",
    layout: "Equipment to show",
    full: "Heating circuit and hot water",
    justHeat: "Heating circuit only",
    justTank: "Hot water only",
    palette: "Color scheme",
    original: "Original",
    automatic: "Automatic",
    light: "Light",
    dark: "Dark",
    density: "Text size",
    standard: "Standard",
    compact: "Compact",
    pump_symbol: "Heat pump symbol",
    fan: "Fan",
    clean_horizon: "Ground heat",
    show_outdoor: "Show outdoor temperature",
    show_updated: "Show last updated",
    show_refresh: "Show refresh button",
    show_enlarge: "Show enlarge button",
    updated: "Updated",
    refresh: "Refresh readings",
    expand: "Enlarge view",
    collapse: "Exit fullscreen",
    refreshing: "Requesting refresh",
    refreshError: "Refresh failed",
    refreshUnavailable: "Refresh unavailable",
    show_targets: "Show target temperatures",
    show_delta: "Show temperature difference (ΔT)",
    show_maintenance: "Show maintenance status",
    maintenance: "Maintenance",
    noneRequired: "None required",
    oneMessage: "1 message",
    twoMessages: "2 messages",
    message: "Message",
    code: "Code",
    priority: "Priority",
    close: "Close",
    animate: "Enable animations",
    show_route: "Show expected water path",
    dhw_priority: "Prefer hot water during estimated charging",
    priorityHelp: "Only for systems that divert heat to the tank during charging. Changes the arrows only.",
    hp: "Heat pump",
    hc: "Heating circuit",
    dhw: "Hot water",
    outside: "Outdoor",
    flow: "Supply",
    ret: "Return",
    delta: "Difference ΔT",
    wpTarget: "Target",
    hkTarget: "Supply target",
    roomTarget: "Room target",
    waterTarget: "Tank target",
    comfort: "Comfort",
    reduced: "Reduced",
    automaticMode: "Automatic",
    protection: "Protection",
    on: "Compressor on",
    off: "Compressor off",
    running: "Running",
    idle: "Idle",
    active: "Active",
    demand: "Demand",
    ready: "Standby",
    unknown: "Unknown",
    na: "N/A",
    qOn: "Output on (Q3)",
    qOff: "Output off (Q3)",
    qUnknown: "Output unknown (Q3)",
    estimatedSource: "Estimated hot-water charging",
    chargingOn: "Charging (estimated)",
    chargingOff: "Idle (estimated)",
    chargingUnknown: "Unknown (estimated)",
    estimatedFlowHint: "Arrows show the expected water path. Hot-water charging is estimated from temperatures. The heat pump symbol shows operation.",
    cooling: "Cooling",
    defrost: "Defrost",
    fault: "Fault",
    offline: "Offline",
    stale: "Stale",
    readings: "Temperature sources",
    activity: "Operating status sources",
    supply: "Heat pump supply temperature",
    returnTemp: "Heat pump return temperature",
    circuit: "Circuit supply temperature",
    water: "Tank temperature",
    controller: "Controller status",
    run: "Heat pump running",
    heat: "Circuit active",
    request: "Circuit demand",
    q3: "DHW output Q3",
    cool: "Cooling active",
    mode: "Heat pump operating mode",
    online: "Gateway online",
    circuitChoice: "Circuit",
    optionalMode: "Optional. Used when the gateway provides a separate operating-mode sensor.",
    sourceDevice: "Heat pump device",
    unmapped: "No automatic match",
    freshness: "Last successful sample timestamp (optional)",
    stale_minutes: "Maximum reading age",
    freshHelp: "Requires a sample timestamp entity. Allow for the integration’s polling interval.",
    flowHint: "Arrows show the expected water path. Q3 reports an output command. The heat pump symbol shows operation.",
    cardName: "ELCO Heat Pump",
    cardDescription: "Heat pump, heating circuit and hot water in one diagram.",
    invalidLayout: "Invalid ELCO card layout",
    invalidZone: "Choose a positive circuit number.",
    invalidEntities: "Check the entity overrides in the card editor.",
  },
  de: {
    zone: "Heizkreis",
    appearance: "Diagrammdarstellung",
    headerControls: "Kopfzeile und Bedienelemente",
    visibleReadings: "Messwerte und Wartung",
    meters: "Externer Stromzähler",
    meterPower: "Elektrische Leistung",
    meterEnergy: "Zählerstand",
    powerLabel: "Leistung",
    energyLabel: "Zählerstand",
    shortEnergyLabel: "Zähler",
    meterHelp: "Leistungs- oder Energiesensor der Wärmepumpe wählen. Die Messwerte stammen direkt vom Zähler und behalten ihre Einheit.",
    mapHelp: "Die Karte ordnet Entitäten automatisch zu. Leere eine Auswahl, um die automatische Zuordnung wiederherzustellen.",
    choose: "Bitte im Karteneditor ein ELCO-Gerät auswählen.",
    missingDevice: "Das ausgewählte Gerät ist nicht verfügbar.",
    loading: "Entitäten werden zugeordnet …",
    registryError: "Entitäten konnten nicht geladen werden.",
    noSource: "Keine passende Entität",
    auto: "Automatisch",
    layout: "Darstellung",
    full: "Heizkreis und Warmwasser",
    justHeat: "Nur Heizkreis",
    justTank: "Nur Warmwasser",
    palette: "Farbschema",
    original: "Original",
    automatic: "Automatisch",
    light: "Hell",
    dark: "Dunkel",
    density: "Schriftgröße",
    standard: "Standard",
    compact: "Kompakt",
    pump_symbol: "Wärmepumpensymbol",
    fan: "Lüfterrad",
    clean_horizon: "Erdwärme",
    show_outdoor: "Außentemperatur anzeigen",
    show_updated: "Letzte Aktualisierung anzeigen",
    show_refresh: "Aktualisieren-Schaltfläche anzeigen",
    show_enlarge: "Vergrößern-Schaltfläche anzeigen",
    updated: "Aktualisiert",
    refresh: "Daten aktualisieren",
    expand: "Ansicht vergrößern",
    collapse: "Vollbild schließen",
    refreshing: "Aktualisierung läuft",
    refreshError: "Aktualisierung fehlgeschlagen",
    refreshUnavailable: "Aktualisieren nicht verfügbar",
    show_targets: "Solltemperaturen anzeigen",
    show_delta: "Spreizung (ΔT) anzeigen",
    show_maintenance: "Wartungsstatus anzeigen",
    maintenance: "Wartung",
    noneRequired: "Kein Bedarf",
    oneMessage: "1 Meldung",
    twoMessages: "2 Meldungen",
    message: "Meldung",
    code: "Code",
    priority: "Priorität",
    close: "Schließen",
    animate: "Animationen aktivieren",
    show_route: "Erwarteten Wasserweg anzeigen",
    dhw_priority: "Warmwasser bei geschätzter Ladung bevorzugen",
    priorityHelp: "Nur für Anlagen mit Warmwasservorrang bei der Speicherladung. Ändert nur die Pfeile.",
    hp: "Wärmepumpe",
    hc: "Heizkreis",
    dhw: "Warmwasser",
    outside: "Außen",
    flow: "Vorlauf",
    ret: "Rücklauf",
    delta: "Spreizung ΔT",
    wpTarget: "WP-Soll",
    hkTarget: "Vorlauf-Soll",
    roomTarget: "Raum-Soll",
    waterTarget: "Speicher-Soll",
    comfort: "Komfort",
    reduced: "Reduziert",
    automaticMode: "Automatik",
    protection: "Schutzbetrieb",
    on: "Verdichter ein",
    off: "Verdichter aus",
    running: "Läuft",
    idle: "Inaktiv",
    active: "Aktiv",
    demand: "Anforderung",
    ready: "Bereit",
    unknown: "Unbekannt",
    na: "k. A.",
    qOn: "Ausgang ein (Q3)",
    qOff: "Ausgang aus (Q3)",
    qUnknown: "Ausgang unbekannt (Q3)",
    estimatedSource: "Geschätzte Warmwasserladung",
    chargingOn: "Lädt (geschätzt)",
    chargingOff: "Inaktiv (geschätzt)",
    chargingUnknown: "Unbekannt (geschätzt)",
    estimatedFlowHint: "Pfeile zeigen den erwarteten Wasserweg. Die Warmwasserladung wird anhand der Temperaturen geschätzt. Das Wärmepumpensymbol zeigt den Betrieb an.",
    cooling: "Kühlen",
    defrost: "Abtauen",
    fault: "Störung",
    offline: "Offline",
    stale: "Veraltet",
    readings: "Temperaturquellen",
    activity: "Quellen für Betriebszustände",
    supply: "WP-Vorlauftemperatur",
    returnTemp: "WP-Rücklauftemperatur",
    circuit: "Heizkreis-Vorlauftemperatur",
    water: "Speichertemperatur",
    controller: "Reglerstatus",
    run: "Wärmepumpe läuft",
    heat: "Heizkreis aktiv",
    request: "Wärmeanforderung",
    q3: "Trinkwasser-Stellglied Q3",
    cool: "Kühlkreis aktiv",
    mode: "Betriebszustand der Wärmepumpe",
    online: "Gateway online",
    circuitChoice: "Heizkreis",
    optionalMode: "Optional. Nur bei Gateways mit eigenem Sensor für den Betriebszustand.",
    sourceDevice: "Wärmepumpengerät",
    unmapped: "Automatische Zuordnung fehlt",
    freshness: "Zeitpunkt der letzten erfolgreichen Abfrage (optional)",
    stale_minutes: "Maximales Datenalter",
    freshHelp: "Nur mit Zeitstempel-Entität. Das Aktualisierungsintervall der Integration berücksichtigen.",
    flowHint: "Pfeile zeigen den erwarteten Wasserweg. Q3 meldet den Schaltbefehl. Das Wärmepumpensymbol zeigt den Betrieb an.",
    cardName: "ELCO Wärmepumpe",
    cardDescription: "Wärmepumpe, Heizkreis und Warmwasser in einem Diagramm.",
    invalidLayout: "Ungültige Darstellung der ELCO-Karte.",
    invalidZone: "Bitte eine positive Heizkreisnummer wählen.",
    invalidEntities: "Bitte die Entitätszuordnung im Karteneditor prüfen.",
  },
  fr: {
    zone: "Circuit de chauffage",
    appearance: "Aspect du schéma",
    headerControls: "En-tête et commandes",
    visibleReadings: "Mesures et entretien",
    meters: "Compteur électrique externe",
    meterPower: "Puissance électrique",
    meterEnergy: "Index du compteur",
    powerLabel: "Puissance",
    energyLabel: "Compteur",
    shortEnergyLabel: "Index",
    meterHelp: "Choisissez le capteur de puissance ou d’énergie de la pompe à chaleur. Les mesures sont indépendantes de Remocon et conservent leur unité.",
    mapHelp: "La carte associe les entités automatiquement. Effacez une sélection pour rétablir l’association automatique.",
    choose: "Sélectionnez un appareil ELCO dans l’éditeur de carte.",
    missingDevice: "L’appareil sélectionné est indisponible.",
    loading: "Recherche des entités…",
    registryError: "Impossible de charger les associations d’entités.",
    noSource: "Aucune entité correspondante",
    auto: "Automatique",
    layout: "Équipements à afficher",
    full: "Chauffage et eau chaude",
    justHeat: "Chauffage seul",
    justTank: "Eau chaude seule",
    palette: "Palette de couleurs",
    original: "Originale",
    automatic: "Automatique",
    light: "Claire",
    dark: "Sombre",
    density: "Taille du texte",
    standard: "Standard",
    compact: "Compacte",
    pump_symbol: "Symbole de la pompe à chaleur",
    fan: "Ventilateur",
    clean_horizon: "Géothermie",
    show_outdoor: "Afficher la température extérieure",
    show_updated: "Afficher la dernière actualisation",
    show_refresh: "Afficher le bouton d’actualisation",
    show_enlarge: "Afficher le bouton d’agrandissement",
    updated: "Mis à jour",
    refresh: "Actualiser les mesures",
    expand: "Agrandir la vue",
    collapse: "Quitter le plein écran",
    refreshing: "Actualisation en cours",
    refreshError: "Échec de l’actualisation",
    refreshUnavailable: "Actualisation indisponible",
    show_targets: "Afficher les consignes",
    show_delta: "Afficher l’écart de température (ΔT)",
    show_maintenance: "Afficher l’état de l’entretien",
    maintenance: "Entretien",
    noneRequired: "Aucun requis",
    oneMessage: "1 message",
    twoMessages: "2 messages",
    message: "Message",
    code: "Code",
    priority: "Priorité",
    close: "Fermer",
    animate: "Activer les animations",
    show_route: "Afficher le trajet prévu de l’eau",
    dhw_priority: "Privilégier l’eau chaude pendant la charge estimée",
    priorityHelp: "Uniquement si la chaleur est dirigée en priorité vers le ballon pendant la charge. Seules les flèches changent.",
    hp: "Pompe à chaleur",
    hc: "Chauffage",
    dhw: "Eau chaude",
    outside: "Extérieur",
    flow: "Départ",
    ret: "Retour",
    delta: "Écart ΔT",
    wpTarget: "Consigne",
    hkTarget: "Cons. départ",
    roomTarget: "Cons. amb.",
    waterTarget: "Cons. ballon",
    comfort: "Confort",
    reduced: "Réduit",
    automaticMode: "Auto",
    protection: "Hors gel",
    on: "Compresseur en marche",
    off: "Compresseur arrêté",
    running: "En marche",
    idle: "En veille",
    active: "Actif",
    demand: "Demande",
    ready: "En veille",
    unknown: "Inconnu",
    na: "N/D",
    qOn: "Sortie active (Q3)",
    qOff: "Sortie inactive (Q3)",
    qUnknown: "Sortie inconnue (Q3)",
    estimatedSource: "Charge estimée du ballon",
    chargingOn: "En charge (estimation)",
    chargingOff: "Au repos (estimation)",
    chargingUnknown: "Inconnu (estimation)",
    estimatedFlowHint: "Les flèches indiquent le trajet prévu de l’eau. La charge du ballon est estimée à partir des températures. Le symbole de la pompe à chaleur indique son fonctionnement.",
    cooling: "Rafraîchissement",
    defrost: "Dégivrage",
    fault: "Défaut",
    offline: "Hors ligne",
    stale: "Données périmées",
    readings: "Sources des températures",
    activity: "Sources des états de fonctionnement",
    supply: "Température de départ de la pompe à chaleur",
    returnTemp: "Température de retour de la pompe à chaleur",
    circuit: "Température de départ du circuit",
    water: "Température du ballon",
    controller: "État du régulateur",
    run: "Pompe à chaleur en marche",
    heat: "Circuit de chauffage actif",
    request: "Demande de chaleur du circuit",
    q3: "Sortie ECS Q3",
    cool: "Rafraîchissement actif",
    mode: "Mode de la pompe à chaleur",
    online: "Passerelle en ligne",
    circuitChoice: "Circuit",
    optionalMode: "Facultatif. Utilisé si la passerelle fournit un capteur de mode de fonctionnement distinct.",
    sourceDevice: "Pompe à chaleur",
    unmapped: "Aucune association automatique",
    freshness: "Horodatage du dernier relevé réussi (facultatif)",
    stale_minutes: "Âge maximal des relevés",
    freshHelp: "Sélectionnez une entité d’horodatage et tenez compte de l’intervalle d’interrogation de l’intégration.",
    flowHint: "Les flèches indiquent le trajet prévu de l’eau. Q3 indique la commande de sortie. Le symbole de la pompe à chaleur indique son fonctionnement.",
    cardName: "Pompe à chaleur ELCO",
    cardDescription: "Pompe à chaleur, circuit de chauffage et eau chaude sur un même schéma.",
    invalidLayout: "Disposition de carte ELCO invalide.",
    invalidZone: "Choisissez un numéro de circuit positif.",
    invalidEntities: "Vérifiez les entités sélectionnées dans l’éditeur de carte.",
  },
};

function profileLanguage(hass) {
  return hass?.language || hass?.locale?.language || document.documentElement?.lang || "en";
}

function translator(hass) {
  const language = profileLanguage(hass).toLowerCase().replaceAll("_", "-");
  const parts = language.split("-");
  const catalogs = [];
  while (parts.length) {
    const tag = parts.join("-");
    if (Object.hasOwn(CARD_MESSAGES, tag)) catalogs.push(CARD_MESSAGES[tag]);
    parts.pop();
  }
  return key => {
    for (const catalog of catalogs) {
      if (Object.hasOwn(catalog, key)) return catalog[key];
    }
    return CARD_MESSAGES.en[key] ?? key;
  };
}

// Ordered, domain-qualified integration keys. Attribute sources use the HA display unit.
const ESTIMATED_CHARGING = "binary_sensor:dhw_charging";
const SOURCES = {
  supply:["sensor:heat_pump_flow_temperature"], returnTemp:["sensor:heat_pump_return_temperature"],
  wpTarget:["sensor:heat_pump_flow_setpoint"], outside:["sensor:outside_temperature"],
  circuit:["sensor:heating_circuit_flow_temperature"],
  hkTarget:["sensor:heating_circuit_flow_setpoint_temperature"],
  roomTarget:["sensor:zone_{z}_desired_temperature","climate:zone_{z}_thermostat:temperature"],
  water:["sensor:dhw_current_temperature","water_heater:domestic_hot_water:current_temperature"],
  waterTarget:["sensor:dhw_effective_target_temperature","sensor:dhw_target_temperature","number:dhw_comfort_temperature","water_heater:domestic_hot_water:temperature"],
  run:["binary_sensor:heat_pump_running"], controller:["sensor:heat_pump_controller_status"],
  heat:["binary_sensor:zone_{z}_heating_active","climate:zone_{z}_thermostat:hvac_action"],
  request:["binary_sensor:zone_{z}_heat_request"], q3:["binary_sensor:dhw_output_active",ESTIMATED_CHARGING],
  cool:["binary_sensor:zone_{z}_cooling_active","climate:zone_{z}_thermostat:hvac_action"],
  mode:["sensor:heat_pump_mode"], online:["binary_sensor:gateway_online"], freshness:[],
  updated:["sensor:last_successful_update"], refresh:["button:refresh"],
  code1:["sensor:maintenance_code_1"], priority1:["sensor:maintenance_priority_1"],
  code2:["sensor:maintenance_code_2"], priority2:["sensor:maintenance_priority_2"],
  meterPower:[], meterEnergy:[],
};
const METERS = ["meterPower","meterEnergy"];
const MEASUREMENTS = ["outside","supply","returnTemp","wpTarget","circuit","hkTarget","roomTarget","water","waterTarget"];
const STATUS = ["controller","run","heat","request","q3","mode","cool","online"];
const registryCache = new WeakMap();
const registryGroups = new WeakMap();
const EMPTY_ROWS = Object.freeze([]);

function deviceGroups(hass) {
  if (!hass?.entities) return {};
  if (registryGroups.has(hass.entities)) return registryGroups.get(hass.entities);
  const groups = {};
  for (const entity of Object.values(hass.entities)) {
    if (entity.platform !== "elco_aerotop" || !entity.device_id || entity.disabled_by) continue;
    (groups[entity.device_id] ??= []).push(entity.entity_id);
  }
  registryGroups.set(hass.entities, groups);
  return groups;
}
function selectedDevice(hass, config) {
  const ids = Object.keys(deviceGroups(hass));
  return config.device_id || (ids.length === 1 ? ids[0] : "");
}
function registryFor(hass, device) {
  const ids = deviceGroups(hass)[device];
  if (!ids?.length) return null;
  const signature = ids.slice().sort().join("|");
  let cache = registryCache.get(hass.connection);
  if (!cache) { cache = new Map(); registryCache.set(hass.connection, cache); }
  const previous = cache.get(device);
  if (previous?.signature === signature && (!previous.failedAt || Date.now()-previous.failedAt < 30000)) return previous;
  const record = {signature};
  cache.set(device, record);
  record.promise = hass.callWS({type:"config/entity_registry/get_entries",entity_ids:ids}).then(entries => {
    record.rows = Object.values(entries).filter(row => row?.device_id === device && row.platform === "elco_aerotop" && !row.disabled_by);
  }).catch(() => { record.failedAt = Date.now(); });
  return record;
}
function zoneList(rows) {
  const zones = new Set();
  for (const row of rows) {
    const match = row.unique_id?.match(/_zone_(\d+)_/);
    if (match) zones.add(Number(match[1]));
  }
  return [...zones].sort((a,b) => a-b);
}
function resolveSources(rows, config, zone) {
  const result = {};
  const indexed = new Map();
  for (const row of rows) {
    if (!row.unique_id) continue;
    const domain = row.entity_id.split(".")[0];
    // Gateway identifiers are normalized to uppercase. Entity keys start in lowercase.
    const split = row.unique_id.search(/_(?=[a-z])/);
    if (split < 0) continue;
    const key = row.unique_id.slice(split+1);
    indexed.set(domain+":"+key,row);
  }
  for (const [role, candidates] of Object.entries(SOURCES)) {
    const override = role==="refresh" ? undefined : config.entities?.[role];
    if (override) {
      const domain = override.split(".")[0];
      const attr = candidates.find(s => s.startsWith(domain+":"))?.split(":")[2];
      result[role] = {id:override,attr};
      continue;
    }
    for (const candidate of candidates) {
      const [domain,key,attr] = candidate.replace("{z}",zone).split(":");
      // The unnumbered circuit flow/target is the primary circuit.
      if (zone !== 1 && (role === "circuit" || role === "hkTarget") && !key.startsWith("zone_")) continue;
      const row = indexed.get(domain+":"+key);
      if (!row) continue;
      result[role] = {id:row.entity_id,attr};
      if (key==="heating_circuit_flow_temperature" || key==="heating_circuit_flow_setpoint_temperature") {
        result[role].checkLegacyPlaceholder = !row.capabilities?.elco_circuit_item_confirmed;
      }
      break;
    }
  }
  for (const [role,key] of [["thermostat","climate:zone_"+zone+"_thermostat"],["waterHeater","water_heater:domestic_hot_water"]]) {
    const row=indexed.get(key);
    if(row) result[role]={id:row.entity_id};
  }
  if (result.q3 && result.q3.id === indexed.get(ESTIMATED_CHARGING)?.entity_id) {
    result.q3.estimated = true;
    // A priority valve is a property of one installation. Never mix devices or bypass Q3.
    const local = role => SOURCES[role].some(candidate => {
      const key = candidate.replace("{z}",zone).split(":").slice(0,2).join(":");
      return result[role] && indexed.get(key)?.entity_id === result[role].id;
    });
    const fault = indexed.get("binary_sensor:controller_error");
    if (fault) result.controllerError = {id:fault.entity_id};
    result.q3.priorityEligible = !indexed.has("binary_sensor:dhw_output_active") &&
      ["run","heat","mode","updated"].every(local) &&
      ["controller","online","cool"].every(role=>!result[role] || local(role));
  }
  return result;
}
function usesChargingEstimate(hass, binding) {
  if (!binding) return false;
  // An explicit override can point to an ELCO estimate on another device.
  const entry = hass.entities?.[binding.id];
  return binding.estimated === true || (binding.id.startsWith("binary_sensor.") &&
    entry?.platform === "elco_aerotop" && entry.translation_key === "dhw_charging");
}
function hasReadingSource(hass, binding) {
  if (!binding?.checkLegacyPlaceholder) return Boolean(binding);
  // An old registry entry may have no live entity. HA can also restore it
  // as unavailable, carrying the capabilities saved at its last registration.
  const state=hass.states[binding.id];
  return Boolean(state && (!state.attributes.restored || state.attributes.elco_circuit_item_confirmed));
}
const unavailable = new Set(["unknown","unavailable","none",""]);
function sample(hass, binding) {
  const entity = hass.states[binding?.id];
  if (!entity || entity.attributes?.restored || unavailable.has(entity.state)) return null;
  const value = binding.attr ? entity.attributes[binding.attr] : entity.state;
  if (value == null || unavailable.has(String(value))) return null;
  return {value,entity};
}
function meterReading(hass,binding,role) {
  const reading=sample(hass,binding);
  if(!reading || hass.connection?.connected===false || !binding.id.startsWith("sensor."))return null;
  const {entity,value}=reading;
  const {device_class:kind,unit_of_measurement:unit,state_class:stateClass}=entity.attributes||{};
  if(role==="meterPower"){
    if(kind!=="power" || !["W","kW","MW"].includes(unit))return null;
  }else if(kind!=="energy" || !["Wh","kWh","MWh","GWh"].includes(unit) ||
      (stateClass && !["total","total_increasing"].includes(stateClass)))return null;
  if(!/^[+\-]?(?:\d+\.?\d*|\.\d+)(?:e[+\-]?\d+)?$/i.test(String(value)) ||
     !Number.isFinite(Number(value)) || Number(value)<0)return null;
  return hass.formatEntityState?.(entity) ?? String(value)+" "+unit;
}
function maintenanceStatus(hass, sources, stop) {
  const readings = {};
  const roles = ["code1", "priority1", "code2", "priority2"];
  for (const role of roles) readings[role] = stop ? null : sample(hass, sources[role])?.value;
  // The controller can send either a bare code or a code followed by localized text.
  const codes = [readings.code1, readings.code2].map(value => {
    const match = /^(\d+)(?:\s*:.*)?$/u.exec(String(value ?? "").trim());
    return match ? Number(match[1]) : null;
  });
  const count = codes.filter(code => code > 0).length;
  let summary = "unknown";
  if (codes.every(code => code === 0)) summary = "noneRequired";
  if (count === 1) summary = "oneMessage";
  if (count === 2) summary = "twoMessages";
  return { available: roles.some(role => sources[role]), readings, summary: stop || summary, count };
}
function roomMode(hass, thermostat) {
  const climate = sample(hass, thermostat)?.entity;
  if (climate?.state === "auto") return "automaticMode";
  if (climate?.state !== "heat" && climate?.state !== "cool") return null;
  switch (climate.attributes?.preset_mode) {
    case "comfort": return "comfort";
    case "eco": return "reduced";
    case "Protection": return "protection";
    default: return null;
  }
}
function flag(hass, source, role) {
  const value = sample(hass,source)?.value;
  if (value === "on" || value === true) return true;
  if (value === "off" || value === false) return false;
  if (source?.attr === "hvac_action" && ["heating","cooling","idle","off"].includes(value)) return value === (role === "cool" ? "cooling" : "heating");
  return null;
}
function temperature(hass, source) {
  const data = sample(hass,source);
  if (!data || String(data.value).trim()==="") return null;
  const n = Number(data.value);
  const unit = data.entity.attributes.unit_of_measurement ?? data.entity.attributes.temperature_unit ??
    (source.attr ? hass.config?.unit_system?.temperature : null);
  if (!Number.isFinite(n)) return null;
  if (unit === "°C") return n;
  if (unit === "°F") return (n-32)/1.8;
  if (unit === "K") return n-273.15;
  return null;
}
function numberFormat(hass) {
  const profile = hass.locale || {};
  const language = profileLanguage(hass).replaceAll("_", "-");
  const locale = ({comma_decimal:"en-US",decimal_comma:"de-DE",space_comma:"fr-FR",system:globalThis.navigator?.language})[profile.number_format] || language;
  return new Intl.NumberFormat(locale,{minimumFractionDigits:1,maximumFractionDigits:1,useGrouping:profile.number_format!=="none"});
}
// BSB line 8006, Brötje RVS 61 replacement-controller manual, table 13.
// https://polo.broetje.de/pdf/ma-ersatzregler_rvs_61_fuerrvs_51_bsw_a.serie_e_7306074-02.pdf#page=167
// Unknown codes
// are deliberately opaque. Text matching supports older sensors and manual overrides.
const BSB_STATUS = new Map([
  [2, "fault"], [25, "idle"], [51, "idle"],
  [44, "on"], [45, "on"], [46, "on"], [47, "on"],
  [125, "defrost"], [192, "defrost"], [193, "defrost"], [194, "defrost"], [195, "defrost"],
  [127, "cooling"], [128, "cooling"], [207, "cooling"], [208, "cooling"],
  [209, "cooling"], [210, "cooling"],
]);

function priorityDeadline(hass, sources, config, now) {
  if (config.dhw_priority!==true || !sources.q3?.priorityEligible) return null;
  const value=sample(hass,sources.updated)?.value;
  if(typeof value!=="string" || !/^\d{4}-\d{2}-\d{2}T/.test(value))return null;
  const stamp=Date.parse(value);
  const minutes=Math.min(config.stale_minutes ?? 150,150);
  if (!Number.isFinite(stamp) || stamp>now || !(minutes>0)) return null;
  return stamp+minutes*60000;
}

function operation(hass, sources, config, now) {
  const read = role => String(sample(hass,sources[role])?.value ?? "").trim();
  const raw = read("controller"), mode = read("mode").toLowerCase();
  const code = sample(hass, sources.controller)?.entity.attributes?.status_code;
  const controllerState = BSB_STATUS.get(code);
  const legacyText = code === undefined ? raw.toLowerCase() : "";
  const directOn = controllerState === "on" || /^(?:compressor|verdichter)\s*(?:1|2)?\s*(?:on|ein)$/.test(legacyText);
  const directIdle = controllerState === "idle" || /^(?:no request|keine anforderung|standby|bereitschaft)$/.test(legacyText);
  const run = flag(hass,sources.run);
  const conflict = (directOn && run===false) || (directIdle && run===true);
  const running = conflict ? null : directOn ? true : directIdle ? false : run;
  const heat = flag(hass,sources.heat,"heat"), cool = flag(hass,sources.cool,"cool");
  const request = flag(hass,sources.request), q3 = flag(hass,sources.q3);
  const words = legacyText+" "+mode;
  let special = "";
  if (controllerState === "fault" || /fault|störung|system_fail|soft_fail/.test(words)) special="fault";
  else if (controllerState === "defrost" || /abtau|defrost/.test(words)) special="defrost";
  else if (controllerState === "cooling" || cool===true || /cooling|kühl/.test(words)) special="cooling";
  const stamp=sample(hass,sources.freshness);
  const limit=config.stale_minutes ?? 150;
  const sampleTime=stamp ? Date.parse(stamp.value) : NaN;
  const stale=!!sources.freshness && (!Number.isFinite(sampleTime) || now-sampleTime>limit*60000);
  const offline=flag(hass,sources.online)===false || hass.connection?.connected===false;
  const stop=offline?"offline":stale?"stale":"";
  // A new/opaque controller status must never be treated as a verified hydraulic route.
  const safeController=(!sources.controller || directOn || directIdle) &&
    (!sources.mode || ["heating","booster_heating","rating_heating_mode","cascade_heating"].includes(mode));
  let route="none";
  if (!stop && !special && safeController && running===true && config.show_route!==false) {
    if (heat===true && q3===false && config.layout!=="justTank") route="heat";
    if (q3===true && config.layout!=="justHeat") {
      const deadline=priorityDeadline(hass,sources,config,now);
      const priority=heat===true && deadline!==null && now<=deadline &&
        (!sources.controllerError || flag(hass,sources.controllerError)===false) &&
        (!sources.cool || cool===false) && (!sources.online || flag(hass,sources.online)===true);
      if (heat===false || priority) route="tank";
    }
  }
  return {raw,stop,special,running,heat,request,q3,route,directOn,conflict};
}

function resolvedPalette(choice, darkMode) {
  return choice==="automatic" ? (darkMode ? "dark" : "light") : choice;
}
template.content.querySelector("style").textContent += `
  :host {
    --elco-ui-tile-edge:var(--elco-ui-line);
    --elco-ui-hot-label:var(--elco-ui-supply);
    --elco-ui-cool-label:var(--elco-ui-return);
    --elco-ui-reading-ink:var(--elco-ui-ink)
  }
  :host([data-palette="dark"]), :host([data-palette="original"]) {
    --elco-ui-panel:#172832; --elco-ui-tile:#293d47;
    --elco-ui-ink:#f1f5f6; --elco-ui-muted:#bacbd1; --elco-ui-line:#50636a;
    --elco-ui-idle:#90a1a8; --elco-ui-supply:#f8b47e; --elco-ui-return:#66dace; --elco-ui-active:#95dfcf
  }
  :host([data-palette="dark"]) {
    --elco-ui-panel:#1c1c1c; --elco-ui-tile:#282828;
    --elco-ui-ink:#e1e1e1; --elco-ui-muted:#aaa; --elco-ui-line:#383838;
    --elco-ui-idle:#aaa
  }
  :host([data-palette="dark"][data-ha-dark]) {
    --elco-ui-panel:var(--card-background-color,#1c1c1c);
    --elco-ui-tile:var(--secondary-background-color,#282828);
    --elco-ui-ink:var(--primary-text-color,#e1e1e1);
    --elco-ui-muted:var(--secondary-text-color,#aaa);
    --elco-ui-line:var(--divider-color,#383838);
    --elco-ui-tile-edge:var(--ha-card-border-color,var(--elco-ui-line));
    --elco-ui-idle:var(--elco-ui-muted)
  }
  :host([data-palette="dark"][data-ha-dark]) .card {
    background:var(--ha-card-background,var(--elco-ui-panel))
  }
  :host([data-palette="original"]) {
    --elco-ui-panel:#fff; --elco-header-ink:#425b65; --elco-header-line:#bdcbd0
  }
  :host([data-palette="light"]) {
    --elco-ui-panel:#fff; --elco-ui-tile:#e5e5e5;
    --elco-ui-ink:#212121; --elco-ui-muted:#616161; --elco-ui-line:rgba(0,0,0,.12);
    --elco-ui-idle:#9e9e9e; --elco-ui-supply:#a54a10; --elco-ui-return:#006e66; --elco-ui-active:#276959
  }
  :host([data-palette="light"]) .board > svg {
    --elco-ui-supply:#f8b47e; --elco-ui-return:#66dace
  }
  /* Use the former Home Assistant scheme's theme values when the host is light.
     Fixed Light keeps its light surfaces and text when the surrounding dashboard is dark. */
  :host([data-palette="light"][data-ha-light]) {
    --elco-ui-panel:var(--ha-card-background,var(--card-background-color,#fff));
    --elco-ui-tile:var(--secondary-background-color,#e5e5e5);
    --elco-ui-ink:var(--primary-text-color,#212121);
    --elco-ui-muted:color-mix(in srgb,var(--secondary-text-color,#727272) 79%,var(--elco-ui-ink));
    --elco-ui-line:var(--divider-color,rgba(0,0,0,.12)); --elco-ui-idle:var(--state-inactive-color,#9e9e9e);
  }`;

class DeviceView extends HTMLElement {
  set hass(value) { this._hass=value; this.updateView(); }
  setConfig(config) {
    if (!config || (config.layout && !["full","justHeat","justTank"].includes(config.layout))) throw new Error(translator(this._hass)("invalidLayout"));
    if (config.zone!=null && (!Number.isInteger(Number(config.zone)) || Number(config.zone)<1)) throw new Error(translator(this._hass)("invalidZone"));
    if (config.entities!=null && (typeof config.entities!=="object" || Array.isArray(config.entities) ||
      Object.entries(config.entities).some(([key,id])=>!(key in SOURCES) || (id!=null && (typeof id!=="string" || (id && !/^[a-z0-9_]+\.[a-z0-9_]+$/.test(id))))))) throw new Error(translator(this._hass)("invalidEntities"));
    this._config={...OPTIONS,...config};
    if(this._config.palette==="system")this._config.palette="light";
    this._sourceKey=null;
    this.updateView();
  }
  connectedCallback() { this.updateView(); }
  updateView() {
    if (!this._hass || !this._config || !this.isConnected) return;
    const device=selectedDevice(this._hass,this._config);
    const record=device ? registryFor(this._hass,device) : null;
    if (this._record!==record) {
      this._record=record;
      this._sourceKey=null;
      if (record && !record.rows && !record.failedAt) record.promise.then(()=>{
        if(this._record===record && this.isConnected) this.updateView();
      });
    }
    const rows=record?.rows || EMPTY_ROWS;
    if(this._sourceKey!==rows || this._sourceDevice!==device) {
      this._sourceKey=rows;
      this._sourceDevice=device;
      this._zones=zoneList(rows);
      this._zone=Number(this._config.zone ?? this._zones[0] ?? 1);
      this._sources=resolveSources(rows,this._config,this._zone);
      this._snapshot=null;
    }
    const notice=!device?"choose":!record?"missingDevice":record.failedAt?"registryError":!record.rows?"loading":"";
    this.draw(notice);
  }
}

class ElcoHeatPumpCard extends DeviceView {
  static getConfigElement() { return document.createElement(TYPE+"-editor"); }
  static getStubConfig(hass) {
    const device=selectedDevice(hass,{});
    return device?{device_id:device}:{};
  }
  getGridOptions() {
    // HA always offers full width and auto height. Equal limits lock each numeric slider.
    const config=this._config;
    const columns=config?.grid_options?.columns ?? config?.layout_options?.grid_columns;
    const rows=typeof columns==="number"?5:8;
    return {columns:"full",rows:"auto",min_columns:12,max_columns:12,min_rows:rows,max_rows:rows};
  }
  getCardSize() { return Math.max(1,Math.ceil((this.offsetHeight || 400)/50)); }
  constructor() {
    super();
    const root=this.attachShadow({mode:"open"});
    root.append(template.content.cloneNode(true));
    this.board=root.querySelector(".board");
    this.stage=root.querySelector(".stage");
    this.notice=root.querySelector(".notice");
    this.updateTime=root.querySelector("ha-relative-time");
    this.missingTime=root.querySelector(".missing-time");
    this.refreshButton=root.querySelector(".refresh");
    this.refreshButton.addEventListener("click",()=>this.refresh());
    this.fields=Object.fromEntries([...root.querySelectorAll("[data-field]")].map(el=>[el.dataset.field,el]));
    this.labels=[...root.querySelectorAll("[data-i]")];
    this.visibility=[...root.querySelectorAll("[data-option],[data-source]")];
    this.branches=[...root.querySelectorAll(".branches")];
    this.nativeDialog=root.querySelector("ha-dialog.expanded-view");
    this.fallbackDialog=root.querySelector("dialog.expanded-view");
    this.nativeMaintenance=root.querySelector("ha-dialog.maintenance-details");
    this.fallbackMaintenance=root.querySelector("dialog.maintenance-details");
    this.maintenanceTable=this.fallbackMaintenance.querySelector("table");
    this.maintenanceButton=root.querySelector(".maintenance-row");
    this.maintenanceFields=root.querySelectorAll("[data-detail]");
    this.maintenanceButton.addEventListener("click",()=>this.openMaintenance());
    this.nativeMaintenance.addEventListener("closed",event=>{
      if(event.target!==this.nativeMaintenance)return;
      this.nativeMaintenance.open=false;
      if(!this.maintenanceButton.hidden)this.maintenanceButton.focus();
    });
    this.dialog=this.fallbackDialog;
    this.nativeDialog.addEventListener("closed",event=>{
      if(event.target===this.nativeDialog && this.stage.parentElement===this.nativeDialog)this.setExpanded(false);
    });
    this.fallbackDialog.querySelector("button").addEventListener("click",()=>this.setExpanded(false));
    this.expandButton=root.querySelector(".fullscreen-button");
    this.controls=root.querySelectorAll("[data-control]");
    this.expandButton.addEventListener("click",()=>this.setExpanded(!this.dialog.open));
    this.fallbackDialog.addEventListener("cancel",event=>{event.preventDefault();this.setExpanded(false)});
    const open=event=>{
      const id=event.target.closest("[data-entity]")?.dataset.entity;
      if (!id || (event.type==="keydown" && !["Enter"," "].includes(event.key))) return;
      if(event.type==="keydown" && event.target.tagName==="BUTTON")return;
      if(event.type==="keydown") event.preventDefault();
      this.dispatchEvent(new CustomEvent("hass-more-info",{detail:{entityId:id},bubbles:true,composed:true}));
    };
    root.addEventListener("click",open);
    root.addEventListener("keydown",open);
  }
  connectedCallback() {
    super.connectedCallback();
    const label=this.board.querySelector(".pumpdelta .label");
    if(typeof ResizeObserver==="function"){
      this._observer=new ResizeObserver(entries=>{
        for(const entry of entries){
          const target=entry.target;
          if(target===label)continue;
          const height=target.hidden?0:target.getBoundingClientRect().height;
          const dimension=target===this.notice?"--notice-height":"--header-height";
          this.stage.style.setProperty(dimension,height+"px");
        }
        if(!label.getBoundingClientRect().width)return;
        const ctx=document.createElement("canvas").getContext("2d");
        if(!ctx)return;
        const style=getComputedStyle(label);
        ctx.font=style.fontWeight+" "+style.fontSize+" "+style.fontFamily;
        const inset=-ctx.measureText(label.textContent.charAt(0)).actualBoundingBoxLeft;
        if(Number.isFinite(inset))label.closest(".pump-details").style.setProperty("--ink-inset",inset+"px");
      });
      this._observer.observe(label);
      this._observer.observe(this.shadowRoot.getElementById("top-bar"));
      this._observer.observe(this.notice);
    }
  }
  disconnectedCallback() { clearTimeout(this._ageTimer); this._observer?.disconnect(); this._snapshot=null; }
  openMaintenance() {
    if(customElements.get("ha-dialog")){
      this.nativeMaintenance.append(this.maintenanceTable);
      this.nativeMaintenance.open=true;
    }else{
      this.fallbackMaintenance.append(this.maintenanceTable);
      this.fallbackMaintenance.showModal();
    }
  }
  setExpanded(expand) {
    if(expand && !this._config?.show_enlarge)return;
    if(expand){
      this.dialog=customElements.get("ha-dialog")?this.nativeDialog:this.fallbackDialog;
      this.dialog.append(this.stage);
      if(this.dialog===this.nativeDialog)this.dialog.open=true;
      else this.dialog.showModal();
    }else{
      if(this.dialog===this.nativeDialog)this.dialog.open=false;
      else this.dialog.close();
      this.nativeDialog.before(this.stage);
    }
    this._snapshot=null;
    this.updateView();
    if(!expand)this.expandButton.focus();
  }
  async refresh() {
    if(!this._config.show_refresh || this._refreshing || this.refreshButton.disabled)return;
    const id=this._sources.refresh?.id;
    if(!id)return;
    this._refreshing=true;
    this.updateView();
    try {
      await this._hass.callService("button","press",{}, {entity_id:id});
    } catch(error) {
      this.dispatchEvent(new CustomEvent("hass-notification",{bubbles:true,composed:true,
        detail:{message:[translator(this._hass)("refreshError"),error?.message].filter(Boolean).join(" · ")}}));
    } finally {
      this._refreshing=false;
      this.updateView();
    }
  }
  draw(notice) {
    const hass=this._hass,cfg=this._config,src=this._sources;
    const lang=profileLanguage(hass);
    const unit=hass.config?.unit_system?.temperature==="°F"?"°F":"°C";
    const now=Date.now();
    const signals=operation(hass,src,cfg,now);
    const estimated = usesChargingEstimate(hass, src.q3);
    const snapshot=[cfg,src,lang,hass.locale,unit,notice,signals.stop,signals.route,estimated,hass.themes?.darkMode,this._refreshing,hass.connection?.connected,
      ...Object.values(src).map(binding=>hass.states[binding.id])];
    if(this._snapshot && snapshot.every((v,i)=>this._snapshot[i]===v) && snapshot.length===this._snapshot.length)return;
    this._snapshot=snapshot;
    clearTimeout(this._ageTimer);
    const timestamp=sample(hass,src.freshness);
    if(!signals.stop){
      const deadlines=[];
      if(timestamp)deadlines.push(Date.parse(timestamp.value)+(cfg.stale_minutes??150)*60000);
      if(signals.route==="tank" && signals.heat===true)deadlines.push(priorityDeadline(hass,src,cfg,now));
      const expiry=Math.min(...deadlines)-now+1;
      if(Number.isFinite(expiry) && expiry>0)this._ageTimer=setTimeout(()=>{this._snapshot=null;this.updateView()},Math.min(expiry,2147483647));
    }
    const t=translator(hass), fmt=numberFormat(hass);
    const numeric=role=>temperature(hass,src[role]);
    const temp=role=>{
      const v=numeric(role);
      return v==null?t("na"):fmt.format(unit==="°F"?v*1.8+32:v)+" "+unit;
    };
    const f=numeric("supply"),r=numeric("returnTemp");
    const {stop,special,running,heat,request,q3,route,directOn,raw,conflict}=signals;
    const maintenance=maintenanceStatus(hass,src,stop);
    const pump=stop?t(stop):special?t(special):conflict?t("unknown"):directOn?t("on"):
      running!==null?t(running?"running":"idle"):raw || t("unknown");
    const values={
      pump,heat:stop?t(stop):heat===true?t("active"):request===true?t("demand"):heat===false&&request===false?t("ready"):t("unknown"),
      tank:stop?t(stop):t((estimated?"charging":"q") + (q3===true?"On":q3===false?"Off":"Unknown")),
      supply:temp("supply"),returnTemp:temp("returnTemp"),water:temp("water"),circuit:temp("circuit"),outside:temp("outside"),
      delta:f==null||r==null?t("na"):fmt.format((f-r)*(unit==="°F"?1.8:1))+(unit==="°F"?" °F":" K"),
      maintenanceSummary:t(maintenance.summary),
      meterPower:meterReading(hass,src.meterPower,"meterPower")??t("na"),
      meterEnergy:meterReading(hass,src.meterEnergy,"meterEnergy")??t("na"),
    };
    for(const role of ["wpTarget","roomTarget","hkTarget","waterTarget"])values[role]=t(role)+" "+temp(role);
    const mode = !stop && numeric("roomTarget") !== null && roomMode(hass, src.thermostat);
    if (mode) values.roomTarget += " · " + t(mode);
    this.dataset.palette=resolvedPalette(cfg.palette,hass.themes?.darkMode);
    this.toggleAttribute("data-ha-light",hass.themes?.darkMode===false);
    this.toggleAttribute("data-ha-dark",hass.themes?.darkMode===true);
    this.style.colorScheme=this.dataset.palette==="dark"?"dark":"light";
    this.stage.dataset.view=cfg.layout;
    this.board.dataset.pumpSymbol=cfg.pump_symbol;
    this.stage.toggleAttribute("data-fixed-rows",typeof (cfg.grid_options?.rows ?? cfg.layout_options?.grid_rows)==="number");
    this.board.dataset.run=String(!stop && running===true && special!=="fault");
    this.board.dataset.heat=String(!stop && !special && heat===true);
    this.board.dataset.q3=String(!stop && q3===true);
    if(this.board.dataset.route!==route && route!=="none"){
      for(const group of this.branches){const p=group.querySelector("."+route+"-in,."+route+"-out");if(p)group.append(p)}
    }
    this.board.dataset.route=route;
    this.stage.dataset.density=cfg.density;
    this.board.classList.toggle("paused",!cfg.animate);
    for(const el of this.labels){
      const key=el.dataset.i;
      el.textContent=t(key==="energyLabel" && values.meterEnergy.length>15?"shortEnergyLabel":key);
    }
    const visible={header:cfg.show_outdoor||cfg.show_updated||cfg.show_refresh,updated:cfg.show_updated,refresh:cfg.show_refresh,
      showOutdoor:cfg.show_outdoor,targets:cfg.show_targets,spread:cfg.show_delta && Boolean(src.supply) && Boolean(src.returnTemp),
      maintenance:cfg.show_maintenance && maintenance.available,
      meters:Boolean(src.meterPower||src.meterEnergy),meterPower:Boolean(src.meterPower),meterEnergy:Boolean(src.meterEnergy)};
    // Count sources, never samples. Offline meters keep the same layout.
    this.board.dataset.details=String([visible.meterPower,visible.meterEnergy,visible.spread,visible.maintenance].filter(Boolean).length);
    // Readings no entity on this plant can ever fill turn invisible but keep
    // their space, so every other reading stays at its usual position; values
    // that are mapped but momentarily unavailable keep their row and show N/A.
    for(const el of this.visibility){
      const optionHidden=el.dataset.option?!visible[el.dataset.option]:false;
      const sourceHidden=Boolean(el.dataset.source&&!hasReadingSource(hass,src[el.dataset.source]));
      el.hidden=optionHidden;
      el.classList.toggle("sourceless",sourceHidden);
    }
    this.maintenanceButton.toggleAttribute("data-active",maintenance.count>0);
    this.nativeMaintenance.headerTitle=t("maintenance");
    if(!visible.maintenance){
      this.nativeMaintenance.open=false;
      if(this.fallbackMaintenance.open)this.fallbackMaintenance.close();
    }
    for(const el of this.maintenanceFields)el.textContent=maintenance.readings[el.dataset.detail] ?? t("na");
    for(const button of this.controls){
      const id=src[button.dataset.control]?.id;
      const entity=hass.states[id];
      button.disabled=!entity || ["unknown","unavailable"].includes(entity.state) || hass.connection?.connected===false;
      if(button.disabled)delete button.dataset.entity;
      else button.dataset.entity=id;
    }
    const bar=this.shadowRoot.getElementById("top-bar");
    const parent=visible.header?bar:this.board;
    if(this.expandButton.parentElement!==parent)parent.append(this.expandButton);
    const expanded=this.dialog.open;
    this.nativeDialog.headerTitle=t("hp");
    this.fallbackDialog.setAttribute("aria-label",t("hp"));
    this.fallbackDialog.querySelector("strong").textContent=t("hp");
    this.fallbackDialog.querySelector("button").setAttribute("aria-label",hass.localize?.("ui.common.close") || t("collapse"));
    this.expandButton.hidden=expanded || !cfg.show_enlarge;
    this.expandButton.title=t(expanded?"collapse":"expand");
    this.expandButton.setAttribute("aria-label",this.expandButton.title);
    this.expandButton.querySelector("path").setAttribute("d",expanded?"M3 9h6V3m6 0v6h6M3 15h6v6m6 0v-6h6":"M9 3H3v6m12-6h6v6M3 15v6h6m12-6v6h-6");
    if(cfg.show_updated){
      const last=sample(hass,src.updated);
      const valid=Number.isFinite(Date.parse(last?.value));
      this.updateTime.hidden=!valid;
      this.missingTime.hidden=valid;
      this.updateTime.hass=hass;
      this.updateTime.datetime=valid?last.value:undefined;
      this.updateTime.title=valid?(hass.formatEntityState?.(last.entity)??last.value):"";
      if(!customElements.get("ha-relative-time"))this.updateTime.textContent=this.updateTime.title;
    }
    if(cfg.show_refresh){
      const button=hass.states[src.refresh?.id];
      // An available HA button has state "unknown" until its first press.
      const available=button && button.state!=="unavailable" && !button.attributes?.restored && hass.connection?.connected!==false;
      this.refreshButton.disabled=Boolean(this._refreshing || !available);
      this.refreshButton.title=t(this._refreshing?"refreshing":available?"refresh":"refreshUnavailable");
      this.refreshButton.setAttribute("aria-label",this.refreshButton.title);
      this.refreshButton.setAttribute("aria-busy",String(Boolean(this._refreshing)));
    }
    const aliases={pump:src.controller?"controller":"run",heat:heat===null?"request":"heat",tank:"q3"};
    for(const [key,el] of Object.entries(this.fields)){
      const id=src[aliases[key]??key]?.id;
      if(el.textContent!==values[key])el.textContent=values[key];
      if(id){
        el.dataset.entity=id;el.tabIndex=0;el.setAttribute("role","button");
        const entity=hass.states[id];
        el.title=(entity?.attributes.friendly_name || id)+(key==="pump" && raw?" · "+raw:"");
        el.setAttribute("aria-label",el.title+" · "+values[key]);
        if(METERS.includes(key))el.title+=" · "+values[key];
      }else if(el.hasAttribute("data-entity")){
        delete el.dataset.entity;el.removeAttribute("tabindex");el.removeAttribute("role");el.removeAttribute("aria-label");el.removeAttribute("title");
      }
      el.classList.toggle("active",!stop && ({pump:!special&&running,heat:!special&&heat,tank:q3})[key]===true);
      el.classList.toggle("waiting",key==="heat" && !stop && !special && !heat && request===true);
    }
    this.board.querySelector("svg.scheme").setAttribute("aria-label",t(estimated?"estimatedFlowHint":"flowHint"));
    this.board.querySelector("svg.scheme").setAttribute("role","img");
    this.board.querySelector("svg.scheme").removeAttribute("aria-hidden");
    this.board.querySelector("svg.scheme").style.pointerEvents="none";
    this.notice.hidden=!notice;this.notice.textContent=notice?t(notice):"";
    this.stage.hidden=!!notice && !Object.keys(src).length;
  }
}

function selectField(name, options) {
  return {name,selector:{select:{mode:"dropdown",options}}};
}
function allowedDomains(role) {
  if(role==="freshness") return ["sensor"];
  const domains=SOURCES[role].map(source=>source.split(":")[0]);
  if(MEASUREMENTS.includes(role))domains.push("sensor","number");
  return [...new Set(domains)];
}

class ElcoHeatPumpEditor extends DeviceView {
  constructor() {
    super();
    this.form=document.createElement("ha-form");
    this.attachShadow({mode:"open"}).append(this.form);
    this.form.addEventListener("value-changed",event=>this.changed(event));
  }
  changed(event) {
    event.stopPropagation();
    const data=event.detail.value;
    const config={...this._config};
    const entities={...config.entities};
    for(const key of Object.keys(OPTIONS))config[key]=data[key];
    for(const role of [...MEASUREMENTS,...STATUS,...METERS,"freshness"]){
      if(data[role])entities[role]=data[role];else delete entities[role];
    }
    if(data.device_id!==this._sourceDevice){
      if(data.device_id)config.device_id=data.device_id;else delete config.device_id;
      delete config.zone;
      delete config.dhw_priority;
      delete config.entities;
    }else{
      if(data.zone && Number(data.zone)!==this._zone){
        config.zone=Number(data.zone);
        for(const key of ["heat","cool","request","roomTarget","circuit","hkTarget"])delete entities[key];
      }
      if(Object.keys(entities).length)config.entities=entities;else delete config.entities;
    }
    if(!data.freshness && this._config.entities?.freshness)delete config.stale_minutes;
    else if(data.freshness && Number(data.stale_minutes)!==(config.stale_minutes??150)){
      if(data.stale_minutes>0)config.stale_minutes=Number(data.stale_minutes);else delete config.stale_minutes;
    }
    for(const [key,value] of Object.entries(OPTIONS))if(config[key]===value)delete config[key];
    this.setConfig(config);
    this.dispatchEvent(new CustomEvent("config-changed",{detail:{config},bubbles:true,composed:true}));
  }
  draw(notice) {
    const hass=this._hass,cfg=this._config,t=translator(hass),device=this._sourceDevice;
    const choices=this._zones.includes(this._zone)?this._zones:[...this._zones,this._zone].sort((a,b)=>a-b);
    const language=profileLanguage(hass);
    const estimated=usesChargingEstimate(hass,this._sources.q3);
    const priority=this._sources.q3?.priorityEligible===true;
    const structure=JSON.stringify([language,choices,Boolean(cfg.entities?.freshness),estimated,priority]);
    this.form.hass=hass;
    if(this._structure!==structure){
      const options=(name,keys)=>({...selectField(name,keys.map(value=>({value,label:t(value)}))),required:true});
      const switches=names=>names.map(name=>({name,selector:{boolean:{}}}));
      const panel=(name,icon,schema)=>({type:"expandable",name,icon,flatten:true,schema});
      const sources=roles=>roles.map(name=>({name,selector:{entity:{filter:{
        domain:allowedDomains(name),...(name==="freshness"?{device_class:"timestamp"}:{})
      }}}}));
      const equipment=[{name:"device_id",required:true,selector:{device:{filter:{integration:"elco_aerotop"}}}}];
      if(choices.length>1)equipment.push({...selectField("zone",choices.map(z=>({value:String(z),label:t("circuitChoice")+" "+z}))),required:true});
      const activity=sources([...STATUS,"freshness"]);
      if(cfg.entities?.freshness)activity.push({name:"stale_minutes",selector:{number:{min:1,max:10080,step:1,mode:"box",unit_of_measurement:"min"}}});
      this.form.schema=[
        ...equipment,options("layout",["full","justHeat","justTank"]),
        panel("appearance","mdi:palette-outline",[
          options("palette",["original","automatic","light","dark"]),options("density",["standard","compact"]),
          options("pump_symbol",["fan","clean_horizon"]),...switches(["show_route",...(priority?["dhw_priority"]:[]),"animate"])
        ]),
        panel("headerControls","mdi:tune",switches(["show_outdoor","show_updated","show_refresh","show_enlarge"])),
        panel("visibleReadings","mdi:thermometer",switches(["show_targets","show_delta","show_maintenance"])),
        panel("readings","mdi:thermometer-lines",sources(MEASUREMENTS)),
        panel("activity","mdi:pulse",activity),
        panel("meters","mdi:meter-electric-outline",METERS.map(name=>({name,selector:{entity:{filter:{
          domain:"sensor",device_class:name==="meterPower"?"power":"energy"
        }}}}))),
      ];
      this.form.computeLabel=field=>field.name==="device_id"?t("sourceDevice"):t(field.name==="q3" && estimated?"estimatedSource":field.name);
    }
    const data={...Object.fromEntries(Object.keys(OPTIONS).map(k=>[k,cfg[k]])),...cfg.entities,
      device_id:device,zone:String(this._zone),stale_minutes:cfg.stale_minutes??150};
    const dataKey=JSON.stringify(data);
    if(this._dataKey!==dataKey){this._dataKey=dataKey;this.form.data=data}
    // Refresh helper text when source readings or mappings change; keep the selectors mounted.
    const descriptions={};
    for(const [role,binding] of Object.entries(this._sources)){
      if(!hasReadingSource(hass,binding))continue;
      const entity=hass.states[binding.id],value=sample(hass,binding);
      let state=t("na");
      if(value)state=binding.attr?String(value.value):hass.formatEntityState?.(entity)??String(value.value);
      descriptions[role]=(entity?.attributes.friendly_name || binding.id)+" · "+state;
    }
    const roles=[...MEASUREMENTS,...STATUS,...METERS];
    const helpKey=JSON.stringify([language,descriptions,notice]);
    if(this._helpKey!==helpKey){
      this.form.computeHelper=field=>{
        if(field.name==="device_id")return notice && notice!=="loading"?t(notice):"";
        if(field.name==="readings" || field.name==="activity")return t("mapHelp");
        if(field.name==="freshness")return t("freshHelp");
        if(field.name==="dhw_priority")return t("priorityHelp");
        if(field.name==="meters")return t("meterHelp");
        if(field.name==="mode" && !descriptions.mode)return t("optionalMode");
        if(roles.includes(field.name))return descriptions[field.name]||t("unmapped");
        return "";
      };
    }
    this._helpKey=helpKey;this._structure=structure;
  }
}
if(!customElements.get(TYPE))customElements.define(TYPE,ElcoHeatPumpCard);
if(!customElements.get(TYPE+"-editor"))customElements.define(TYPE+"-editor",ElcoHeatPumpEditor);
window.customCards ??= [];
if(!window.customCards.some(card=>card.type===TYPE))window.customCards.push({
  type:TYPE, preview:true,
  get name() { return translator()("cardName"); },
  get description() { return translator()("cardDescription"); },
});
