"""Limelight multi-ball distance and route tester. Python 3.9+, no dependencies.
Run: py limelight_distance_tester.py
A dashboard opens in your browser; keep this terminal open. Ctrl+C stops it.
Camera: USB at 172.28.0.1, REST :5807/results, MJPEG :5800.
Geometry assumes balls rest on a level floor, camera roll=0, and target
angles point at ball centers. This is a stationary planning/accuracy tester,
not robot control or persistent field tracking. See dashboard instructions.
"""
import json
import math
import re
import threading
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def host_name(value):
    value = str(value).strip()
    host = urllib.parse.urlsplit(value if '://' in value else 'http://' + value).hostname
    if not host or not re.fullmatch(r'[A-Za-z0-9.-]+', host):
        raise ValueError('Enter a camera IPv4 address or hostname.')
    return host


def finite(value, name):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(name + ' must be finite.')
    return value


def project_targets(payload, settings):
    if not isinstance(payload, dict):
        raise ValueError('Camera JSON must be an object.')
    data = payload.get('Results', payload)
    if not isinstance(data, dict):
        raise ValueError('Camera Results must be an object.')
    height = finite(settings['height'], 'Height')
    radius = finite(settings['radius'], 'Radius')
    tilt = finite(settings['tilt'], 'Tilt')
    forward_offset = finite(settings['forward'], 'Forward offset')
    right_offset = finite(settings['right'], 'Right offset')
    yaw = math.radians(finite(settings['yaw'], 'Yaw'))
    if not 0 <= radius < height or not -89 < tilt < 89:
        raise ValueError('Height must exceed radius; tilt must be between -89 and 89 degrees.')
    expected = int(settings['pipeline'])
    if data.get('pID') != expected:
        raise ValueError(f"Camera pipeline is {data.get('pID', '?')}; expected {expected}. Change it in camera settings.")
    result = {'balls': [], 'warnings': [], 'frame': data.get('fidx'),
              'stamp': data.get('ts_us', data.get('ts')), 'pipeline': expected}
    if not data.get('v'):
        result['warnings'].append('No valid targets (v=0).')
        return result
    source = settings.get('source', 'Auto')
    if source == 'Auto':
        source = 'Detector' if data.get('Detector') else 'Retro'
    targets = data.get(source, [])
    if not isinstance(targets, list):
        raise ValueError(source + ' is not a target array.')
    # Never duplicate the top-level primary target when a multi-target array exists.
    if not targets and settings.get('source', 'Auto') == 'Auto' and not settings.get('class_filter'):
        if 'tx' in data and 'ty' in data:
            targets = [data]
            result['warnings'].append('Only primary-target data available; multi-ball results are absent.')
    beta = math.radians(tilt)
    for i, target in enumerate(targets, 1):
        try:
            if not isinstance(target, dict):
                raise ValueError('Malformed target')
            label = str(target.get('class', ''))
            class_filter = settings.get('class_filter', '').strip()
            if class_filter and label.casefold() != class_filter.casefold():
                continue
            xkey, ykey = ('txnc', 'tync') if settings.get('optical') else ('tx', 'ty')
            if xkey not in target or ykey not in target:
                raise ValueError('Requested angle fields missing; choose tx/ty or update camera firmware')
            tx = finite(target[xkey], 'tx')
            ty = finite(target[ykey], 'ty') * (-1 if settings.get('flip') else 1)
            if abs(tx) >= 89 or abs(ty) >= 89:
                raise ValueError('Target angle outside usable range')
            a, b = math.radians(tx), math.radians(ty)
            denominator = math.sin(beta) - math.tan(b) * math.cos(beta)
            if denominator <= 1e-5:
                raise ValueError('Ray is at/above horizon; check tilt and ty')
            f = (height-radius) * (math.cos(beta) + math.tan(b)*math.sin(beta)) / denominator
            r = (height-radius) * math.tan(a) / denominator
            if f <= 0:
                raise ValueError('Target is behind camera')
            rf = forward_offset + f*math.cos(yaw) - r*math.sin(yaw)
            rr = right_offset + f*math.sin(yaw) + r*math.cos(yaw)
            result['balls'].append(dict(id=i, label=label, tx=tx, ty=ty,
                area=finite(target.get('ta', 0), 'Area'), forward=rf, right=rr,
                camera_distance=math.hypot(f, r), distance=math.hypot(rf, rr)))
        except (ValueError, TypeError, OverflowError) as exc:
            result['warnings'].append(f'Target {i} skipped: {exc}')
    if not result['balls'] and not result['warnings']:
        result['warnings'].append('No matching targets in ' + source + '. Check pipeline and class filter.')
    result['source'] = source
    return result


HTML = r'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Limelight • Ball & route tester</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#101820;color:#e7edf2;font:15px system-ui,Segoe UI,sans-serif}main{max-width:1500px;margin:auto;padding:24px}h1{font-size:26px;margin:0}h2{font-size:18px;margin:0 0 14px}.sub,small{color:#a7bac8}.top{display:flex;justify-content:space-between;gap:20px;align-items:center}.badge{background:#233849;padding:10px;border-radius:8px}.panel{background:#182530;border:1px solid #304250;border-radius:12px;padding:18px;margin-top:16px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.fields{display:flex;flex-wrap:wrap;gap:12px;align-items:end}label{display:flex;flex-direction:column;gap:6px;font-size:13px}label.check{flex-direction:row;align-items:center}input,select,button{font:inherit;color:inherit;background:#101c26;border:1px solid #4d6373;border-radius:6px;padding:8px}input[type=number]{width:115px}input[type=checkbox]{width:auto}button{cursor:pointer;background:#294657}button.primary{background:#357a43}button:disabled{opacity:.5;cursor:default}a{color:#a2dfa7}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:right;padding:9px;border-bottom:1px solid #304250}th:first-child,td:first-child{text-align:left}.scroll{overflow:auto;max-height:310px}canvas{display:block;width:100%;height:390px;background:#0c1720;border-radius:8px}#camera{width:100%;height:330px;object-fit:contain;background:#0c1720}#status{margin-top:14px;color:#c1deeb;overflow-wrap:anywhere}.metrics{font-size:21px;color:#a9e9ad;margin:12px 0}#legs{line-height:1.7}details{line-height:1.7}summary{cursor:pointer}p{line-height:1.55}#cameraNote{display:block;min-height:36px;margin-top:8px}@media(max-width:950px){.grid{grid-template-columns:1fr}main{padding:12px}.top{display:block}}
</style><main><div class="top"><div><h1>Limelight / Ball & route tester</h1><p class="sub">Live distances · intake-aware collection route · estimated travel time</p></div><span class="badge">PC testing • no robot connection required</span></div>
<section class="panel"><div class="fields"><label>Camera IP / hostname<input id="host" value="172.28.0.1"></label><button id="connect" class="primary">Connect / apply setup</button><button id="freeze">Freeze detections</button><label class="check"><input id="demo" type="checkbox">Demo (4 simulated balls)</label><a id="settingsLink" target="_blank" rel="noopener">Camera settings ↗</a></div><div id="status">Waiting…</div></section>
<section class="panel"><h2>Camera geometry</h2><div class="fields">
<label>Lens height (cm)<input id="height" type="number" value="25.093596" step="0.01"></label><label>Ball radius (cm)<input id="radius" type="number" value="3.68500" step="0.01"></label><label>Downward tilt (°)<input id="tilt" type="number" value="75.0" step="0.1"></label><label>Expected pipeline<input id="pipeline" type="number" value="1" step="1" min="0"></label><label>Target source<select id="source"><option>Auto</option><option>Retro</option><option>Detector</option></select></label><label>Detector class (optional)<input id="class_filter" placeholder="Exact class name"></label>
<label>Camera forward offset (cm)<input id="forward" type="number" value="18.243467" step="0.1"></label><label>Camera right offset (cm)<input id="right" type="number" value="0" step="0.1"></label><label>Camera yaw, right + (°)<input id="yaw" type="number" value="0" step="0.1"></label><label class="check"><input id="optical" type="checkbox">Use txnc / tync</label><label class="check"><input id="flip" type="checkbox">Invert ty</label></div><p class="sub">Offsets are measured from robot centre to camera lens. With zero offsets, the route starts below the lens. Apply setup after changes; verify your real height, radius and tilt.</p></section>
<section class="panel"><h2>Ball matching / jitter filtering</h2><div class="fields">
<label>Match tx / ty tolerance (°)<input id="matchAngle" type="number" min="0.01" step="0.1" value="2"></label>
<label>Match area change (%)<input id="matchArea" type="number" min="0" max="100" step="5" value="35"></label>
<label>Duplicate tx / ty tolerance (°)<input id="duplicateAngle" type="number" min="0" step="0.1" value="0.5"></label>
<button id="resetTracking">Reset ball IDs</button></div><p class="sub">Matching requires both angles and relative area to be close. Nearby duplicate detections in one frame are merged before matching. Set duplicate tolerance to 0 to disable merging if separate balls are close together. Settings apply immediately. Positions are smoothed; missing balls keep their ID for 0.8 seconds but are excluded from the route.</p></section>
<div class="grid"><section class="panel"><h2>Camera preview</h2><img id="camera" alt="Start preview to view the Limelight stream"><small id="cameraNote">The stream is independent of detection polling; it may lag behind the table.</small><div class="fields"><button id="preview">Start / retry preview</button><a id="streamLink" target="_blank" rel="noopener">Open stream ↗</a></div></section>
<section class="panel"><h2>Top-down path <small> / cm</small></h2><canvas id="map"></canvas><small>Forward is up; right is right. Numbers are stable ball IDs while matched; briefly missing balls are not drawn.</small></section></div>
<section class="panel"><h2>Robot / intake geometry</h2><div class="fields">
<label class="check"><input id="intakeEnabled" type="checkbox" checked>Plan using intake width</label>
<label>Intake opening width (cm)<input id="intakeWidth" type="number" min="0.1" step="1" value="40"></label>
<label>Robot centre → intake front (cm)<input id="intakeFront" type="number" min="0" step="1" value="20"></label>
<label>Clearance at each edge (cm)<input id="intakeMargin" type="number" min="0" step="0.5" value="2"></label>
<label>Extra drive-through (cm)<input id="intakeOverrun" type="number" min="0" step="1" value="5"></label>
</div><p class="sub">Example values only — enter your measurements. Ball radius comes from Camera geometry (click Apply after changing it). A 40 cm intake with 6 cm radius balls and 2 cm edge clearance allows ball centres within 12 cm of the intake centreline. Set camera offsets from the same robot centre.</p></section>
<section class="panel"><h2>Robot field pose</h2><div class="fields">
<label>Robot field X (in)<input id="robotFieldX" type="number" value="72" step="1"></label>
<label>Robot field Y (in)<input id="robotFieldY" type="number" value="72" step="1"></label>
<label>Robot heading (° CCW from +X)<input id="robotHeading" type="number" value="0" step="0.1"></label>
</div><p class="sub">These coordinates place the robot on the FTC field view. +X points right, +Y points up, heading 0° points right, and positive heading rotates counterclockwise. Defaults start at the center of the 144 × 144 field.</p></section>
<section class="panel"><h2>Robot speed & route</h2><div class="fields"><label>Test distance (m)<input id="testDistance" type="number" value="1" min="0.001" step="0.1"></label><label>Time for that distance (s)<input id="testTime" type="number" value="2" min="0.001" step="0.1"></label><label>Pickup delay per ball (s)<input id="pickup" type="number" value="0" min="0" step="0.1"></label><label class="check"><input id="returnStart" type="checkbox">Return to start</label></div><div id="metrics" class="metrics">Waiting for balls</div><div id="route"></div><div id="legs"></div><p class="sub">Intake mode searches candidate approaches through individual balls and groups, keeping the shortest route found (not a guaranteed global optimum). Live mode plans for the nearest 4 valid balls; freeze to choose up to 4. Green bands show the intake opening swept along each collection leg; dashed blue lines show robot-centre motion. Each ball must fit inside the opening including radius and edge clearance. Turns are in place, intake is perpendicular to each driving leg, and turns do not count as pickups. Grey legs are repositioning / return travel. Time includes driving + delay per ball; turning, acceleration, obstacles, intake capacity and body collisions are not modelled.</p></section>
<section class="grid"><section class="panel"><h2>FTC field view <small> / in</small></h2><canvas id="fieldView"></canvas><small>Absolute ball coordinates are shown in Pedro-style field axes: +X right, +Y up, 0° points right. The field spans 0 to 144 in both axes, with center at 72,72.</small></section><section class="panel"><h2>Top-down path <small> / cm</small></h2><canvas id="map"></canvas><small>Local route math stays robot-centric for planning; the field view converts it into absolute field coordinates.</small></section></section>
<section class="panel"><h2>All detected balls</h2><div class="scroll"><table><thead><tr><th>Route</th><th>ID</th><th>Class</th><th>tx °</th><th>ty °</th><th>Area %</th><th>Local forward cm</th><th>Local right cm</th><th>Camera distance cm</th><th>Robot distance cm</th><th>Field X in</th><th>Field Y in</th></tr></thead><tbody id="rows"></tbody></table></div><div class="fields" style="margin-top:16px"><label>Accuracy target<select id="accuracyBall"></select></label><label>Measured camera-floor distance (cm)<input id="measured" type="number" min="0" step="0.1" placeholder="Optional"></label><span id="error"></span><button id="csv">Save this frame to CSV</button></div></section>
<details class="panel"><summary>Setup, assumptions & troubleshooting</summary><ol><li>Connect the Limelight to your PC using a USB data cable. Allow it to boot. Use its IP (usually 172.28.0.1), then Connect.</li><li>Open Camera settings, select your yellow-ball colour pipeline, and match Expected pipeline here. Configure contours to output separate targets. This app reads Retro or Detector arrays; it does not run an additional object detector.</li><li>For a neural Detector pipeline, enter the exact ball class name to exclude other objects. For colour pipelines, each accepted blob is treated as a ball. Touching/overlapping balls merged into one contour remain one detection.</li><li>Use centre targeting, zero camera roll, and a level floor. The geometry assumes the reported point lies at ball-centre height. Crosshair offsets bias tx/ty; use optical angles if provided by your firmware.</li><li>The preview uses the camera MJPEG stream at port 5800. If blank, retry or open the stream/camera settings in another tab. Allow local-network access if your browser asks. Camera video and detections are not frame-synchronised.</li><li>Keep the camera still when comparing a frozen route. Freeze holds detection coordinates only, not the live video. IDs are matched by angles and area, not odometry. Fast camera motion can break matching. Missing tracks expire after 0.8 seconds; no field-position memory, obstacle avoidance or driving commands are provided.</li><li>If frame index/timestamp stops changing for 2 seconds, live results are cleared. A camera without either marker cannot be checked for frozen frames.</li><li>CSV downloads contain the current frame, geometry, selected route order, estimated time, and optional measured-distance error. Close the terminal with Ctrl+C to stop the app.</li></ol></details></main>
<script>
const $=id=>document.getElementById(id);
const setupIds=['host','height','radius','tilt','pipeline','source','class_filter','forward','right','yaw','optical','flip'];
const poseIds=['robotFieldX','robotFieldY','robotHeading'];
let setup={}, balls=[], selected=new Set(), frozen=false, busy=false, generation=0, lastMarker=null,lastChange=0, current=null, plan=null;
// One-to-one association: no old observations are appended as extra balls.
class BallTracker {
 constructor(){this.reset();}
 reset(){this.tracks=[];this.nextId=1;}
 update(observations, now, angle, areaPercent, duplicateAngle){
  const areaGap=(a,b)=>Math.abs(a.area-b.area)/Math.max(Math.abs(a.area),Math.abs(b.area),0.0001)*100;
  const compatible=(a,b,tol)=>a.label===b.label&&Math.abs(a.tx-b.tx)<=tol&&Math.abs(a.ty-b.ty)<=tol&&areaGap(a,b)<=areaPercent;
  const unique=[];
  for(const b of [...observations].sort((a,b)=>b.area-a.area)){
   if(duplicateAngle>0&&unique.some(a=>compatible(a,b,duplicateAngle)))continue;
   unique.push(b);
  }
  this.tracks=this.tracks.filter(t=>now-t.seen<=800);
  const edges=[];
  unique.forEach((b,i)=>this.tracks.forEach((t,j)=>{
   if(compatible(b,t.raw,angle))edges.push({i,j,cost:Math.hypot(b.tx-t.raw.tx,b.ty-t.raw.ty)/angle+areaGap(b,t.raw)/Math.max(areaPercent,1)});
  }));
  edges.sort((a,b)=>a.cost-b.cost);
  const usedBalls=new Set(),usedTracks=new Set(),matches=new Map();
  for(const e of edges){if(!usedBalls.has(e.i)&&!usedTracks.has(e.j)){usedBalls.add(e.i);usedTracks.add(e.j);matches.set(e.i,e.j);}}
  const visible=[];
  unique.forEach((raw,i)=>{
   let t=matches.has(i)?this.tracks[matches.get(i)]:null;
   if(!t){t={id:this.nextId++,raw:{...raw},smooth:{...raw},seen:now};this.tracks.push(t);}
   else{for(const key of ['tx','ty','area','forward','right','camera_distance'])t.smooth[key]=0.4*raw[key]+0.6*t.smooth[key];t.raw={...raw};t.seen=now;}
   t.smooth.distance=Math.hypot(t.smooth.forward,t.smooth.right);
   visible.push({...t.smooth,id:t.id});
  });
  return visible.sort((a,b)=>a.id-b.id);
 }
}
const tracker=new BallTracker();
function tracked(observations){
 const angle=+$('matchAngle').value,area=+$('matchArea').value,duplicate=+$('duplicateAngle').value;
 if(!Number.isFinite(angle+area+duplicate)||angle<=0||area<0||area>100||duplicate<0)throw Error('Invalid matching tolerances.');
 return tracker.update(observations,performance.now(),angle,area,duplicate);
}
$('resetTracking').onclick=()=>{tracker.reset();if(!frozen)clear('Ball IDs reset; waiting for next frame.');};
function readSetup(){const s={};for(const id of setupIds)s[id]=$(id).type==='checkbox'?$(id).checked:$(id).value;return s;}
function readPose(){return {x:+$('robotFieldX').value,y:+$('robotFieldY').value,heading:+$('robotHeading').value};}
function normalizeHost(s){const u=new URL(s.includes('://')?s:'http://'+s);if(!/^[a-zA-Z0-9.-]+$/.test(u.hostname))throw Error('Invalid hostname');return u.hostname;}
function clear(message){balls=[];selected.clear();current=null;plan=null;$('status').textContent=message;render();}
function apply(){try{setup=readSetup();setup.host=normalizeHost(setup.host);generation++;tracker.reset();frozen=false;$('freeze').textContent='Freeze detections';lastMarker=null;lastChange=performance.now();$('camera').removeAttribute('src');$('cameraNote').textContent='Preview stopped. Click Start / retry preview.';$('settingsLink').href=`http://${setup.host}:5801`;$('streamLink').href=`http://${setup.host}:5800`;clear('Connecting…');}catch(e){clear(e.message);}}
$('connect').onclick=apply;$('demo').onchange=apply;
$('preview').onclick=()=>{if($('demo').checked){$('cameraNote').textContent='Demo uses simulated detections; no simulated camera video.';return;}$('camera').src=`http://${setup.host}:5800/?t=${Date.now()}`;$('cameraNote').textContent='Connecting to MJPEG stream. If blank, use Open stream or Camera settings.';};
$('camera').onerror=()=>{$('cameraNote').textContent='Stream could not load. Try Open stream or Camera settings; detection data may still work.';};
$('freeze').onclick=()=>{if(!frozen&&!balls.length)return;frozen=!frozen;generation++;$('freeze').textContent=frozen?'Resume live detections':'Freeze detections';$('status').textContent=frozen?'FROZEN detection snapshot — camera video remains live. Select up to 4 balls.':'Resuming live…';if(!frozen){lastMarker=null;lastChange=performance.now();}render();};
async function poll(){if(!frozen&&!busy){busy=true;const gen=generation;try{const response=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...setup,demo:$('demo').checked}),signal:AbortSignal.timeout(3000)});const data=await response.json();if(gen!==generation)throw Error('Discarded old request');if(!response.ok||data.error)throw Error(data.error||'HTTP '+response.status);const marker=data.frame??data.stamp;if(marker!=null){if(marker!==lastMarker){lastMarker=marker;lastChange=performance.now();}else if(performance.now()-lastChange>2000){throw Error('Stale camera frame (>2 seconds). Live route cleared.');}}current=data;balls=tracked(data.balls);selected=new Set([...balls].sort((a,b)=>a.distance-b.distance).slice(0,4).map(b=>b.id));$('status').textContent=`${$('demo').checked?'DEMO • ':''}${balls.length} valid balls • pipeline ${data.pipeline} • frame ${data.frame??'?'} • ${data.source??''} ${marker==null?'• No freshness marker available. ':''}${data.warnings.join(' | ')}`;render();}catch(e){if(gen===generation)clear('No live results: '+e.message);}finally{busy=false;}}setTimeout(poll,250);}
function robotToField(point, pose){const th=pose.heading*Math.PI/180,c=Math.cos(th),s=Math.sin(th),cmToIn=1/2.54;return {x:pose.x + (point.forward*cmToIn)*c + (point.right*cmToIn)*s, y:pose.y + (point.forward*cmToIn)*s - (point.right*cmToIn)*c};}
function fieldHeadingRad(pose){return pose.heading*Math.PI/180;}
function solvePointRoute(points,back){if(!points.length)return null;let best=null;function visit(left,path,last,len){if(!left.length){const total=len+(back?Math.hypot(last.forward,last.right):0);if(!best||total<best.length)best={order:path,length:total};return;}for(let i=0;i<left.length;i++){const b=left[i];visit(left.filter((_,j)=>i!==j),[...path,b],b,len+Math.hypot(b.forward-last.forward,b.right-last.right));}}visit(points,[],{forward:0,right:0},0);return best;}
function escapeText(v){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function render(){const old=$('accuracyBall').value;const pose=readPose();const fieldBalls=balls.map(b=>({...b,field:robotToField(b,pose)}));$('rows').innerHTML=fieldBalls.map(b=>`<tr><td><input type="checkbox" data-id="${b.id}" ${selected.has(b.id)?'checked':''} ${frozen?'':'disabled'}></td><td>${b.id}</td><td>${escapeText(b.label||'—')}</td>${[b.tx,b.ty,b.area,b.forward,b.right,b.camera_distance,b.distance,b.field.x,b.field.y].map(n=>`<td>${n.toFixed(1)}</td>`).join('')}</tr>`).join('');$('accuracyBall').innerHTML=balls.map(b=>`<option value="${b.id}">Ball ${b.id}</option>`).join('');if(balls.some(b=>String(b.id)===old))$('accuracyBall').value=old;$('rows').querySelectorAll('input').forEach(el=>el.onchange=()=>{const id=+el.dataset.id;if(el.checked&&selected.size>=4){el.checked=false;alert('Select at most 4 balls.');return;}if(el.checked)selected.add(id);else selected.delete(id);updatePlan();});$('csv').disabled=!balls.length;updatePlan();drawField(fieldBalls,pose);accuracy();}
// Test coverage against a finite swept intake segment, not an infinite line.
function sweptPickup(ball,start,end,robot){
 const dx=end.right-start.right,dy=end.forward-start.forward,L=Math.hypot(dx,dy);
 if(L<1e-8)return false;
 const ux=dx/L,uy=dy/L,rx=ball.right-start.right,fy=ball.forward-start.forward;
 const along=rx*ux+fy*uy,across=Math.abs(rx*uy-fy*ux);
 return across<=robot.width/2-robot.radius-robot.margin+1e-7 &&
  along>=robot.front-1e-7 && along<=L+robot.front-robot.radius-robot.overrun+1e-7;
}
function solveIntakeRoute(points,back,robot){
 if(!points.length)return null;
 const half=robot.width/2-robot.radius-robot.margin;
 if(half<0)throw Error('Intake opening is too narrow for the ball diameter plus both edge clearances.');
 const origin={right:0,forward:0},full=(1<<points.length)-1;
 let beam=[{pos:origin,mask:0,length:0,segments:[],order:[]}],best=null;
 // Every expansion collects at least one new ball; at most n pickup legs.
 for(let depth=0;depth<points.length&&beam.length;depth++){
  const next=[];
  for(const state of beam){
   const remaining=full^state.mask;
   for(let subset=remaining;subset;subset=(subset-1)&remaining){
    const group=points.filter((_,i)=>subset&(1<<i));
    const mid={right:group.reduce((v,b)=>v+b.right,0)/group.length,forward:group.reduce((v,b)=>v+b.forward,0)/group.length};
    const base=Math.atan2(mid.right-state.pos.right,mid.forward-state.pos.forward);
    // Centre approach and angular limits that keep the entire group in the mouth.
    let lo=-Math.PI/2,hi=Math.PI/2;
    for(const b of group){const dx=b.right-state.pos.right,dy=b.forward-state.pos.forward,d=Math.hypot(dx,dy);
     let delta=Math.atan2(dx,dy)-base;delta=Math.atan2(Math.sin(delta),Math.cos(delta));
     const spread=d<=half?Math.PI/2:Math.asin(Math.min(1,half/d));lo=Math.max(lo,delta-spread);hi=Math.min(hi,delta+spread);}
    const angles=[base];if(lo<=hi)angles.push(base+lo,base+hi,base+(lo+hi)/2);
    for(const angle of angles){
     const ux=Math.sin(angle),uy=Math.cos(angle);
     const projection=b=>(b.right-state.pos.right)*ux+(b.forward-state.pos.forward)*uy;
     if(group.some(b=>Math.abs((b.right-state.pos.right)*uy-(b.forward-state.pos.forward)*ux)>half+1e-7))continue;
     // If too close to the front edge, back up first. No pickup is credited while backing up.
     const nearest=Math.min(...group.map(projection));
     const retreat=Math.max(0,robot.front-nearest+(nearest<robot.front?robot.radius+1:0));
     const start={right:state.pos.right-retreat*ux,forward:state.pos.forward-retreat*uy};
     const length=Math.max(...group.map(projection))+retreat+robot.radius+robot.overrun-robot.front;
     if(length<=1e-8)continue;
     const end={right:start.right+length*ux,forward:start.forward+length*uy};
     const hits=points.filter((b,i)=>!(state.mask&(1<<i))&&sweptPickup(b,start,end,robot));
     if(!hits.length)continue;
     let mask=state.mask;points.forEach((b,i)=>{if(hits.includes(b))mask|=1<<i;});
     hits.sort((a,b)=>projection(a)-projection(b));
     const segments=[...state.segments];
     if(retreat>1e-7)segments.push({start:state.pos,end:start,length:retreat,hits:[],kind:'Reposition'});
     segments.push({start,end,length,hits,kind:'Collect'});
     const candidate={pos:end,mask,length:state.length+retreat+length,segments,order:[...state.order,...hits]};
     if(mask===full){if(back){const distance=Math.hypot(end.right,end.forward);candidate.length+=distance;candidate.segments.push({start:end,end:origin,length:distance,hits:[],kind:'Return'});}if(!best||candidate.length<best.length)best=candidate;}
     else if(!best||candidate.length<best.length)next.push(candidate);
    }
   }
  }
  // Bounded candidate search keeps live updates responsive. Deduplicate equivalent states.
  next.sort((a,b)=>a.length-b.length);const seen=new Set();beam=[];
  for(const item of next){const key=item.mask+':'+item.pos.right.toFixed(2)+':'+item.pos.forward.toFixed(2);if(!seen.has(key)){seen.add(key);beam.push(item);}if(beam.length>=96)break;}
 }
 return best;
}
function robotSettings(){
 const r={width:+$('intakeWidth').value,front:+$('intakeFront').value,margin:+$('intakeMargin').value,overrun:+$('intakeOverrun').value,radius:+setup.radius};
 if(Object.values(r).some(v=>!Number.isFinite(v)||v<0)||r.width<=0||['intakeWidth','intakeFront','intakeMargin','intakeOverrun'].some(id=>$(id).value===''))throw Error('Enter valid nonnegative robot dimensions; intake width must be positive.');
 return r;
}
function updatePlan(){
 $('legs').textContent='';$('route').textContent='';plan=null;
 try{
  const points=balls.filter(b=>selected.has(b.id)),back=$('returnStart').checked;
  if($('intakeEnabled').checked){const robot=robotSettings();plan=solveIntakeRoute(points,back,robot);if(plan)plan.robot=robot;}
  else{plan=solvePointRoute(points,back);if(plan){let start={right:0,forward:0};plan.segments=[];for(const b of plan.order){plan.segments.push({start,end:b,length:Math.hypot(b.right-start.right,b.forward-start.forward),hits:[b],kind:'Collect'});start=b;}if(back)plan.segments.push({start,end:{right:0,forward:0},length:Math.hypot(start.right,start.forward),hits:[],kind:'Return'});}}
 }catch(e){$('metrics').textContent=e.message;draw();return;}
 if(!plan){$('metrics').textContent='No route — select 1 to 4 valid balls.';draw();return;}
 const d=+$('testDistance').value,t=+$('testTime').value,p=+$('pickup').value;
 if(!Number.isFinite(d+t+p)||d<=0||t<=0||p<0||$('pickup').value===''){plan.seconds=null;$('metrics').textContent='Enter positive test distance/time and a nonnegative pickup delay.';}
 else{plan.speed=d/t;plan.seconds=plan.length/100/plan.speed+p*plan.order.length;$('metrics').textContent=`${plan.speed.toFixed(2)} m/s • ${(plan.length/100).toFixed(2)} m route • ${plan.seconds.toFixed(2)} s estimated`;}
 const pose=readPose();
 $('route').textContent='Start → '+plan.segments.map(s=>s.hits.length?'Collect '+s.hits.map(b=>'B'+b.id).join(' + '):s.kind).join(' → ');
 const list=document.createElement('ol');
 plan.segments.forEach((s,i)=>{const startF=robotToField(s.start,pose),endF=robotToField(s.end,pose),headingDeg=Math.atan2(endF.y-startF.y,endF.x-startF.x)*180/Math.PI;const li=document.createElement('li');li.textContent=`${s.kind}: field (${endF.x.toFixed(1)}, ${endF.y.toFixed(1)}) cm • heading ${headingDeg>=0?'+':''}${headingDeg.toFixed(1)}° from +X • ${(s.length/100).toFixed(2)} m${s.hits.length?' • picks up '+s.hits.map(b=>'B'+b.id).join(', '):''}`;list.appendChild(li);});$('legs').appendChild(list);draw();
}
function drawField(fieldBalls, pose){
  const c=$('fieldView'),ctx=c.getContext('2d'),w=c.clientWidth,h=c.clientHeight,dpr=window.devicePixelRatio||1;
  c.width=w*dpr;c.height=h*dpr;ctx.setTransform(dpr,0,0,dpr,0,0);
  const field=144; // FTC field side length in inches
  const pad=18;
  const scale=Math.min((w-2*pad)/field,(h-2*pad)/field);
  const X=x=>pad+x*scale;
  const Y=y=>h-pad-y*scale;
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#12311f';ctx.fillRect(0,0,w,h);
  ctx.strokeStyle='#d9e2ea';ctx.lineWidth=2;ctx.strokeRect(X(0),Y(field),field*scale,field*scale);
  ctx.setLineDash([8,8]);ctx.strokeStyle='#6b8495';ctx.beginPath();ctx.moveTo(X(field/2),Y(0));ctx.lineTo(X(field/2),Y(field));ctx.moveTo(X(0),Y(field/2));ctx.lineTo(X(field),Y(field/2));ctx.stroke();ctx.setLineDash([]);
  ctx.strokeStyle='#38596d';ctx.lineWidth=1;for(let i=1;i<6;i++){const v=field*i/6;ctx.beginPath();ctx.moveTo(X(v),Y(0));ctx.lineTo(X(v),Y(field));ctx.stroke();ctx.beginPath();ctx.moveTo(X(0),Y(v));ctx.lineTo(X(field),Y(v));ctx.stroke();}
  const robotSize=18,th=fieldHeadingRad(pose),fx=Math.cos(th),fy=Math.sin(th),rx=Math.sin(th),ry=-Math.cos(th),half=robotSize/2;
  const corners=[{x:pose.x+fx*half+rx*half,y:pose.y+fy*half+ry*half},{x:pose.x+fx*half-rx*half,y:pose.y+fy*half-ry*half},{x:pose.x-fx*half-rx*half,y:pose.y-fy*half-ry*half},{x:pose.x-fx*half+rx*half,y:pose.y-fy*half+ry*half}];
  ctx.fillStyle='rgba(78,141,255,0.25)';ctx.strokeStyle='#9cc7ff';ctx.lineWidth=2;ctx.beginPath();corners.forEach((p,i)=>i?ctx.lineTo(X(p.x),Y(p.y)):ctx.moveTo(X(p.x),Y(p.y)));ctx.closePath();ctx.fill();ctx.stroke();
  ctx.strokeStyle='#9cc7ff';ctx.beginPath();ctx.moveTo(X(pose.x),Y(pose.y));ctx.lineTo(X(pose.x+fx*robotSize),Y(pose.y+fy*robotSize));ctx.stroke();
  ctx.fillStyle='#eef6ff';ctx.fillText(`Robot (${pose.x.toFixed(1)}, ${pose.y.toFixed(1)})`,X(pose.x)+8,Y(pose.y)-8);
  for(const b of fieldBalls){ctx.fillStyle=selected.has(b.id)?'#f7d86a':'#f0a34b';ctx.beginPath();ctx.arc(X(b.field.x),Y(b.field.y),Math.max(4,(+setup.radius||3)*scale),0,Math.PI*2);ctx.fill();ctx.fillStyle='#fff';ctx.fillText('B'+b.id,X(b.field.x)+8,Y(b.field.y)-8);}
  ctx.fillStyle='#eef6ff';ctx.fillText('FTC field view (in)',10,16);ctx.fillText('X →',w-42,h-10);ctx.fillText('Y ↑',8,28);
}

function draw(){
 const c=$('map'),ctx=c.getContext('2d'),w=c.clientWidth,h=c.clientHeight,dpr=window.devicePixelRatio||1;c.width=w*dpr;c.height=h*dpr;ctx.scale(dpr,dpr);
 const bounds=[{right:0,forward:0},...balls,...(plan?plan.segments.flatMap(s=>[s.start,s.end]):[])];
 const pad=plan?.robot?plan.robot.width/2+plan.robot.front+15:30;
 const minX=Math.min(...bounds.map(b=>b.right))-pad,maxX=Math.max(...bounds.map(b=>b.right))+pad,minY=Math.min(...bounds.map(b=>b.forward))-pad,maxY=Math.max(70,...bounds.map(b=>b.forward))+pad;
 const scale=Math.min((w-100)/(maxX-minX),(h-70)/(maxY-minY));
 const X=x=>50+(w-100-(maxX-minX)*scale)/2+(x-minX)*scale,Y=y=>h-35-(h-70-(maxY-minY)*scale)/2-(y-minY)*scale;
 ctx.font='12px system-ui';ctx.strokeStyle='#263d4d';ctx.fillStyle='#839cab';let step=Math.pow(10,Math.floor(Math.log10((maxY-minY)/5)));if((maxY-minY)/step>10)step*=5;
 for(let y=Math.ceil(minY/step)*step;y<=maxY;y+=step){ctx.beginPath();ctx.moveTo(35,Y(y));ctx.lineTo(w-15,Y(y));ctx.stroke();ctx.fillText(y.toFixed(0),2,Y(y)+4);}
 for(let x=Math.ceil(minX/step)*step;x<=maxX;x+=step){ctx.beginPath();ctx.moveTo(X(x),20);ctx.lineTo(X(x),h-25);ctx.stroke();ctx.fillText(x.toFixed(0),X(x)-7,h-8);}
 if(plan)for(const [index,s] of plan.segments.entries()){
  const dx=s.end.right-s.start.right,dy=s.end.forward-s.start.forward,L=Math.hypot(dx,dy),ux=L?dx/L:0,uy=L?dy/L:1;
  if(plan.robot&&s.kind==='Collect'){
   const r=plan.robot,a={right:s.start.right+r.front*ux,forward:s.start.forward+r.front*uy},b={right:s.end.right+r.front*ux,forward:s.end.forward+r.front*uy};
   const corners=[{right:a.right+uy*r.width/2,forward:a.forward-ux*r.width/2},{right:b.right+uy*r.width/2,forward:b.forward-ux*r.width/2},{right:b.right-uy*r.width/2,forward:b.forward+ux*r.width/2},{right:a.right-uy*r.width/2,forward:a.forward+ux*r.width/2}];
   ctx.beginPath();corners.forEach((p,i)=>i?ctx.lineTo(X(p.right),Y(p.forward)):ctx.moveTo(X(p.right),Y(p.forward)));ctx.closePath();ctx.fillStyle='rgba(105,220,130,0.17)';ctx.fill();ctx.strokeStyle='#4c945c';ctx.stroke();
   ctx.strokeStyle='#b0efad';ctx.lineWidth=3;ctx.beginPath();ctx.moveTo(X(corners[1].right),Y(corners[1].forward));ctx.lineTo(X(corners[2].right),Y(corners[2].forward));ctx.stroke();ctx.lineWidth=1;
  }
  ctx.strokeStyle=s.kind==='Collect'?'#71c6ff':'#839cab';ctx.setLineDash([5,4]);ctx.beginPath();ctx.moveTo(X(s.start.right),Y(s.start.forward));ctx.lineTo(X(s.end.right),Y(s.end.forward));ctx.stroke();ctx.setLineDash([]);
  ctx.fillStyle='#71c6ff';ctx.fillRect(X(s.end.right)-3,Y(s.end.forward)-3,6,6);ctx.fillText('W'+(index+1),X(s.end.right)+6,Y(s.end.forward)+14);
 }
 for(const b of balls){ctx.fillStyle=selected.has(b.id)?'#f3cf58':'#708494';ctx.beginPath();ctx.arc(X(b.right),Y(b.forward),Math.max(3,(+setup.radius||3)*scale),0,Math.PI*2);ctx.fill();ctx.fillStyle='#edf4f8';ctx.fillText('B'+b.id,X(b.right)+9,Y(b.forward)-8);}
 ctx.fillStyle='#71c6ff';ctx.fillRect(X(0)-6,Y(0)-6,12,12);ctx.fillText('Start',X(0)+12,Y(0)+18);ctx.fillText('Forward ↑',w-90,18);
}
function accuracy(){const b=balls.find(b=>b.id===+$('accuracyBall').value),m=+$('measured').value;$('error').textContent=b&&$('measured').value!==''&&Number.isFinite(m)&&m>=0?`Absolute error: ${Math.abs(b.camera_distance-m).toFixed(1)} cm`:'';}
for(const id of ['testDistance','testTime','pickup','returnStart','intakeEnabled','intakeWidth','intakeFront','intakeMargin','intakeOverrun'])$(id).oninput=updatePlan;
for(const id of poseIds)$(id).oninput=()=>render();$('measured').oninput=accuracy;$('accuracyBall').onchange=accuracy;window.addEventListener('resize',draw);
$('csv').onclick=()=>{if(!balls.length)return;const cols=['saved_at','mode','pipeline','frame','ball_id','class','tx_deg','ty_deg','area','forward_cm','right_cm','camera_distance_cm','robot_distance_cm','field_x_in','field_y_in','route_order','route_m','estimate_s','speed_m_s','pickup_s','return_to_start','measured_camera_cm','absolute_error_cm','pickup_waypoint','waypoint_forward_cm','waypoint_right_cm','intake_enabled','intake_width_cm','intake_front_cm','edge_clearance_cm','extra_drive_cm',...setupIds,'robot_field_x_in','robot_field_y_in','robot_heading_deg'];const time=new Date().toISOString();const rows=balls.map(b=>{const idx=plan?plan.order.findIndex(x=>x.id===b.id):-1;const leg=plan?plan.segments.findIndex(s=>s.hits.some(x=>x.id===b.id)):-1;const waypoint=leg>=0?plan.segments[leg].end:null;const m=$('measured').value!==''&&+$('accuracyBall').value===b.id?+$('measured').value:null;const field=robotToField(b,readPose());return [time,$('demo').checked?'demo':frozen?'frozen':'live',current.pipeline,current.frame,b.id,b.label,b.tx,b.ty,b.area,b.forward,b.right,b.camera_distance,b.distance,field.x,field.y,idx<0?'':idx+1,plan?plan.length/100:'',plan?.seconds??'',plan?.seconds!=null?plan.speed:'',$('pickup').value,$('returnStart').checked,m??'',m!=null?Math.abs(b.camera_distance-m):'',leg>=0?leg+1:'',waypoint?.forward??'',waypoint?.right??'',$('intakeEnabled').checked,$('intakeWidth').value,$('intakeFront').value,$('intakeMargin').value,$('intakeOverrun').value,...setupIds.map(id=>setup[id]),$('robotFieldX').value,$('robotFieldY').value,$('robotHeading').value];});const quote=v=>'"'+String(v??'').replace(/"/g,'""')+'"';const blob=new Blob([[cols,...rows].map(row=>row.map(quote).join(',')).join('\r\n')],{type:'text/csv'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='limelight_balls_'+Date.now()+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
apply();poll();
</script></html>'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, code, body, kind='application/json'):
        raw = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', kind + '; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == '/':
            self.send(200, HTML, 'text/html')
        else:
            self.send(404, '{}')

    def do_POST(self):
        # Only the local dashboard may submit requests to the local proxy.
        origin = self.headers.get('Origin')
        expected = f'http://127.0.0.1:{self.server.server_port}'
        if origin and origin != expected:
            self.send(403, json.dumps({'error': 'Foreign origin rejected'}))
            return
        if self.path != '/api':
            self.send(404, '{}')
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size < 16384:
                raise ValueError('Invalid request size')
            settings = json.loads(self.rfile.read(size))
            if not isinstance(settings, dict):
                raise ValueError('Settings must be an object')
            if settings.get('demo'):
                import time
                payload = dict(pID=int(settings['pipeline']), fidx=int(time.monotonic()*10), v=1,
                    Retro=[dict(tx=x, ty=y, txnc=x, tync=y, ta=1) for x,y in
                           [(-20, 3), (10, 8), (-8, 15), (20, 12)]])
            else:
                host = host_name(settings['host'])
                request = urllib.request.Request(f'http://{host}:5807/results', headers={'Cache-Control':'no-cache'})
                with urllib.request.urlopen(request, timeout=1.5) as response:
                    payload = json.loads(response.read(2_000_000))
            self.send(200, json.dumps(project_targets(payload, settings), allow_nan=False))
        except (ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
            self.send(400, json.dumps({'error': str(exc)}))


def main():
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    url = f'http://127.0.0.1:{server.server_port}'
    print('Limelight multi-ball tester: ' + url)
    print('Keep this terminal open. Press Ctrl+C to stop. No extra packages required.')
    threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
