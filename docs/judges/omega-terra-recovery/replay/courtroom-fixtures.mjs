import {decideSonarGate} from './sonar-gate.mjs';
const sha='93eec8959b138e0bf636b2d41e2de6e770d1052a';
const good={id:1001,name:'SonarCloud Code Analysis',head_sha:sha,app:{id:12526},status:'completed',conclusion:'success',started_at:'2026-12-19T18:37:48Z',details_url:'https://sonarcloud.io/'};
if(decideSonarGate([good],sha,12526,good.name).decision!=='REVIEW') throw Error('Synthetic positive control failed');
const cases={
  missing:[],
  stale:[{...good,head_sha:'871d4451ef4775b6a63f23900852a61828e9e493'}],
  neutral:[{...good,conclusion:'neutral'}],
  failed:[{...good,conclusion:'failure'}],
  older_success_superseded:[good,{...good,id:good.id+1,started_at:'2026-12-19T18:38:59Z',conclusion:'failure'}]
};
const results=Object.entries(cases).map(([label,fixture])=>({label,classification:'SYNTHETIC FIXTURE, NOT A HISTORICAL OR LIVE SONAR RESULT',fixture,outcome:decideSonarGate(fixture,sha,12526,'SonarCloud Code Analysis')}));
if(results.some(x=>x.outcome.decision!=='HOLD'))throw Error('Fixture failed closed-check invariant');
console.log(JSON.stringify({at:new Date().toISOString(),results},null,2));
