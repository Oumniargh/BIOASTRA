export const VITALS = [["hr","Heart rate","bpm"],["hrv","HRV","ms"],["spo2","SpO2","%"],["temp","Core temp","°C"],
  ["sys","Systolic","mmHg"],["dia","Diastolic","mmHg"],["sleep","Sleep","h"],["dose","Radiation today","mSv"]];
export const STATUS = { nominal:{label:"Nominal",icon:"●",rank:2}, advisory:{label:"Advisory",icon:"▲",rank:1}, critical:{label:"Critical",icon:"■",rank:0} };
export const byUrgency = (a,b) => STATUS[a.status].rank - STATUS[b.status].rank || b.drift - a.drift;
export const rangeState = (v,[lo,hi]) => (v < lo ? "low" : v > hi ? "high" : "ok");
export const ago = (iso) => { const m = Math.round((Date.now()-new Date(iso))/60000); return m<1?"just now":m<60?`${m} min ago`:`${Math.round(m/60)} h ago`; };
export const nice = (s) => s.replace(/_/g," ");
export const PLAIN = { nominal:["Normal for you","Your numbers match your usual pattern. Keep to your routine."],
  advisory:["Keep an eye on this","A few numbers are drifting from your usual. Follow the tasks below."],
  critical:["The medical team is acting on this","Your numbers have moved well away from your usual. Follow the tasks below and stay in touch."] };
