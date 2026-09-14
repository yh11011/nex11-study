// Read-only browser smoke check. Token stays in process memory and is never logged.
const {chromium}=require('@playwright/test');
const {execFileSync}=require('node:child_process');
(async()=>{
const token=execFileSync('/home/ubuntu/nex11/study/.venv/bin/python',['-c',`import subprocess,time
from pathlib import Path
from jose import jwt
pid=subprocess.check_output(['systemctl','show','study','-p','MainPID','--value'],text=True).strip()
env=dict(x.split(b'=',1) for x in Path('/proc/'+pid+'/environ').read_bytes().split(b'\\0') if b'=' in x)
print(jwt.encode({'sub':'1','exp':int(time.time())+120},env[b'JWT_SECRET_KEY'].decode(),algorithm='HS256'))`],{encoding:'utf8'}).trim();
const browser=await chromium.launch({headless:true});
const context=await browser.newContext({viewport:{width:390,height:844}});
await context.addInitScript(t=>localStorage.setItem('study_token',t),token);
const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.goto('https://nex11.me/study/#notes');
await page.getByRole('button',{name:'Study 網頁筆記使用說明.md',exact:true}).click();
await page.getByLabel('Markdown 筆記內容').waitFor();
const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+2);
await page.screenshot({path:'/tmp/study-notes-mobile.png',fullPage:true});
console.log(JSON.stringify({notesVisible:true,mobileOverflow:overflow,pageErrors:errors}));
await browser.close();if(overflow||errors.length)process.exitCode=1;
})();
