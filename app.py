import os, json, secrets, time
from pathlib import Path
from urllib.parse import urlencode
from functools import wraps
import requests
from flask import Flask, render_template, request, jsonify, redirect, session, url_for, abort
from dotenv import load_dotenv
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax', SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','true').lower()=='true', PERMANENT_SESSION_LIFETIME=3600*8)
API_KEY = os.getenv('BOT_API_KEY','')
DB = Path(os.getenv('CONFIG_FILE','settings.json'))
DISCORD_CLIENT_ID=os.getenv('DISCORD_CLIENT_ID','')
DISCORD_CLIENT_SECRET=os.getenv('DISCORD_CLIENT_SECRET','')
DISCORD_REDIRECT_URI=os.getenv('DISCORD_REDIRECT_URI','http://localhost:5000/oauth/callback')

DEFAULT={"embeds":True,"embed_color":"#D4AF37","embed_title":"SOL SYSTEM","embed_footer":"SOL SYSTEM • V5 PRO","timestamp":True,
"commands":{"help":{"enabled":True},"ping":{"enabled":True},"ban":{"enabled":True},"kick":{"enabled":True},"clear":{"enabled":True},"serverinfo":{"enabled":True},"userinfo":{"enabled":True},"coinflip":{"enabled":True},"eightball":{"enabled":True},"ticket":{"enabled":True},"warn":{"enabled":True},"timeout":{"enabled":True}},
"automod":{"anti_spam":False,"anti_links":False,"anti_invites":False,"anti_raid":False},
"welcome":{"enabled":False,"channel_id":0,"message":"Welcome {user} to {server}!"},
"logs":{"enabled":False,"channel_id":0},"tickets":{"enabled":False},"leveling":{"enabled":False},"economy":{"enabled":False},"temp_voice":{"enabled":False},"permissions":{}}

def read():
    try:
        data=json.loads(DB.read_text())
        out=DEFAULT.copy(); out.update(data)
        for k in ('automod','welcome','logs','tickets','leveling','economy','temp_voice','commands','permissions'):
            if isinstance(data.get(k),dict): out[k]={**DEFAULT.get(k,{}),**data[k]}
        return out
    except (OSError, ValueError): return json.loads(json.dumps(DEFAULT))

def save(data):
    DB.parent.mkdir(parents=True,exist_ok=True)
    tmp=DB.with_suffix(DB.suffix+'.tmp'); tmp.write_text(json.dumps(data,indent=2)); tmp.replace(DB)

def logged_in(fn):
    @wraps(fn)
    def wrapped(*a,**kw):
        if not session.get('user'): return redirect(url_for('login'))
        return fn(*a,**kw)
    return wrapped

def csrf_ok(): return secrets.compare_digest(str(request.headers.get('X-CSRF-Token','')),str(session.get('csrf','')))

def authorized_guild(guild_id):
    return any(str(g.get('id'))==str(guild_id) and (int(g.get('permissions',0)) & (0x20|0x8)) for g in session.get('guilds',[]))

@app.after_request
def security_headers(resp):
    resp.headers['X-Content-Type-Options']='nosniff'; resp.headers['X-Frame-Options']='DENY'; resp.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    return resp

@app.route('/')
def home():
    if not session.get('user'): return render_template('index.html', logged_in=False, config=read(), guilds=[])
    return render_template('index.html', logged_in=True, config=read(), guilds=session.get('guilds',[]), username=session['user'].get('username','Discord user'), csrf=session.get('csrf',''))

@app.route('/login')
def login():
    if not DISCORD_CLIENT_ID or not DISCORD_CLIENT_SECRET: return 'Discord OAuth is not configured. Set DISCORD_CLIENT_ID, DISCORD_CLIENT_SECRET and DISCORD_REDIRECT_URI.',503
    state=secrets.token_urlsafe(32); session['oauth_state']=state
    params={'client_id':DISCORD_CLIENT_ID,'redirect_uri':DISCORD_REDIRECT_URI,'response_type':'code','scope':'identify guilds','state':state,'prompt':'consent'}
    return redirect('https://discord.com/oauth2/authorize?'+urlencode(params))

@app.route('/oauth/callback')
def oauth_callback():
    state=request.args.get('state',''); expected=session.pop('oauth_state',None)
    if not expected or not secrets.compare_digest(state,expected): abort(400,'Invalid OAuth state')
    code=request.args.get('code')
    if not code: abort(400,'Missing OAuth code')
    try:
        token=requests.post('https://discord.com/api/oauth2/token',data={'client_id':DISCORD_CLIENT_ID,'client_secret':DISCORD_CLIENT_SECRET,'grant_type':'authorization_code','code':code,'redirect_uri':DISCORD_REDIRECT_URI},headers={'Content-Type':'application/x-www-form-urlencoded'},timeout=15).json()
        if 'access_token' not in token: abort(502,'Discord token exchange failed')
        headers={'Authorization':f"Bearer {token['access_token']}"}
        user=requests.get('https://discord.com/api/users/@me',headers=headers,timeout=15).json()
        guilds=requests.get('https://discord.com/api/users/@me/guilds',headers=headers,timeout=15).json()
        if not isinstance(guilds,list): abort(502,'Could not load Discord servers')
    except requests.RequestException: abort(502,'Discord OAuth request failed')
    session.clear(); session.permanent=True; session['user']=user; session['guilds']=guilds; session['csrf']=secrets.token_urlsafe(32)
    return redirect(url_for('home'))

@app.route('/logout',methods=['POST'])
@logged_in
def logout():
    if not csrf_ok(): abort(400,'Invalid CSRF token')
    session.clear(); return redirect(url_for('home'))

@app.route('/save',methods=['POST'])
@logged_in
def save_settings():
    if not csrf_ok(): return jsonify(ok=False,error='CSRF validation failed'),400
    d=request.get_json(silent=True)
    if not isinstance(d,dict): return jsonify(ok=False,error='Expected JSON object'),400
    c=read()
    for k in ('embeds','timestamp'):
        if k in d and not isinstance(d[k],bool): return jsonify(ok=False,error=f'{k} must be boolean'),400
        if k in d: c[k]=d[k]
    for k,maxlen in [('embed_color',7),('embed_title',100),('embed_footer',200)]:
        if k in d:
            v=str(d[k])
            if len(v)>maxlen or (k=='embed_color' and (len(v)!=7 or not v.startswith('#'))): return jsonify(ok=False,error=f'Invalid {k}'),400
            c[k]=v
    for group in ('automod','welcome','logs','tickets','leveling','economy','temp_voice','commands','permissions'):
        if group in d:
            if not isinstance(d[group],dict): return jsonify(ok=False,error=f'{group} must be an object'),400
            c[group]=d[group]
    try:
        if 'channel_id' in c.get('welcome',{}): c['welcome']['channel_id']=int(c['welcome']['channel_id'] or 0)
        if len(str(c.get('welcome',{}).get('message','')))>1000: raise ValueError('Welcome message is too long')
    except (ValueError,TypeError) as e: return jsonify(ok=False,error=str(e)),400
    save(c); return jsonify(ok=True,message='Saved. Bot polls the configuration every 15 seconds.')

@app.route('/api/bot/config')
def bot_config():
    if not API_KEY or not secrets.compare_digest(request.headers.get('X-BOT-KEY',''),API_KEY): return jsonify(error='unauthorized'),401
    return jsonify(read())

@app.route('/api/bot/status')
@logged_in
def bot_status():
    base=os.getenv('BOT_STATUS_URL','http://127.0.0.1:8081').rstrip('/')
    try:
        r=requests.get(base+'/health',timeout=3); return jsonify(r.json()),r.status_code
    except requests.RequestException: return jsonify(ok=False,online=False,error='Bot status endpoint unavailable'),503

@app.route('/health')
def health(): return jsonify(ok=True)

if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.getenv('PORT',5000)))
