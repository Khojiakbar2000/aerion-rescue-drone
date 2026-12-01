export type MissionRecord={id:string;date:string;mode:string;video:string;candidates:number;dateSource:string;kind?:'image'|'video'};
export function summarizeActivity(records:MissionRecord[],now=new Date(),length=365){
 const today=now.toISOString().slice(0,10);const end=new Date(`${today}T00:00:00Z`).getTime();const start=end-(length-1)*86400000;const seen=new Set<string>();
 const days=Array.from({length},(_,i)=>({date:new Date(start+i*86400000).toISOString().slice(0,10),missions:[] as MissionRecord[],count:0,candidates:0}));const byDate=new Map(days.map(d=>[d.date,d]));
 for(const record of records){if(seen.has(record.id))continue;seen.add(record.id);const day=byDate.get(record.date);if(!day)continue;day.missions.push(record);day.count++;day.candidates+=record.candidates}
 let longest=0,streak=0;for(const d of days){streak=d.count?streak+1:0;longest=Math.max(longest,streak)}let i=days.length-1;if(!days[i].count)i--;let current=0;for(;i>=0&&days[i].count;i--)current++;
 return {today,days,totalMissions:days.reduce((n,d)=>n+d.count,0),totalCandidates:days.reduce((n,d)=>n+d.candidates,0),currentStreak:current,longestStreak:longest,activeDays:days.filter(d=>d.count).length};
}
