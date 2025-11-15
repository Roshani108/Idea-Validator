from flask import Flask, render_template, request, send_file, session, redirect, url_for, flash, g
import io, base64, secrets, string, sqlite3, matplotlib, requests, os
from datetime import datetime
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from pptx import Presentation
from pptx.util import Inches
from bs4 import BeautifulSoup

app = Flask(__name__)
app.secret_key = 'win2025'

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect('users.db')
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e): db = g.pop('db', None); db and db.close()

# DB INIT
with sqlite3.connect('users.db') as c:
    c.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT, created_at TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY, user_id INTEGER, idea TEXT, viability REAL, demand INTEGER, risk TEXT, chart TEXT, created_at TEXT, share_id TEXT UNIQUE)')

def get_ai_pivot(*_): return secrets.choice(["Add mobile app", "Go viral on TikTok", "Add subscription", "Partner with Amazon"])
def estimate_market_size(idea): return f"${sum({'AI':200,'app':100,'smart':80,'health':150}.get(w.lower(),10) for w in idea.split()[:3])}M"

def get_trends(idea):
    try:
        from pytrends.request import TrendReq
        pytrends = TrendReq()
        pytrends.build_payload([idea[:50]], timeframe='today 12-m')
        return int(pytrends.interest_over_time().mean().iloc[0])
    except: return 40

def count_patents(idea):
    try:
        r = requests.get(f"https://patents.google.com/?q={idea.replace(' ', '+')}", headers={'User-Agent': 'Mozilla/5.0'}, timeout=5)
        return min(len(BeautifulSoup(r.text, 'html.parser').find_all('div', class_='result-item')), 10)
    except: return 2

def create_chart(demand, viability):
    fig, ax = plt.subplots(figsize=(5,3))
    ax.bar(['Demand', 'Viability'], [demand, viability*10], color=['#10b981', '#6366f1'])
    ax.set_ylim(0,100)
    for i,v in enumerate([demand, viability*10]): ax.text(i, v+3, str(int(v)), ha='center', fontweight='bold')
    buf = io.BytesIO()
    plt.savefig(buf, format='png', bbox_inches='tight', dpi=100)
    buf.seek(0); plt.close()
    return base64.b64encode(buf.read()).decode()

def generate_pdf(idea, demand, risk, viability, chart_b64, market_size, ai_pivot):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    w, h = letter
    c.setFont("Helvetica-Bold", 16); c.drawString(100, h-100, "IdeaValidator PRO")
    c.setFont("Helvetica", 12)
    c.drawString(100, h-130, f"Idea: {idea}")
    c.drawString(100, h-150, f"Viability: {viability}/10 | TAM: {market_size}")
    c.drawString(100, h-170, f"Pivot: {ai_pivot}")
    c.drawImage(ImageReader(io.BytesIO(base64.b64decode(chart_b64))), 100, h-400, 400, 200)
    c.showPage(); c.save(); buf.seek(0)
    return buf

def generate_pptx(idea, viability, chart_b64):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "IdeaValidator PRO"
    slide.placeholders[1].text = f"{idea}\nViability: {viability}/10"
    slide.shapes.add_picture(io.BytesIO(base64.b64decode(chart_b64)), Inches(1), Inches(2), Inches(8))
    buf = io.BytesIO(); prs.save(buf); buf.seek(0)
    return buf

@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        idea = request.form.get('idea', '').strip()
        if not idea: flash("Enter an idea!", "error"); return redirect('/')
        demand = get_trends(idea)
        patents = count_patents(idea)
        risk = "High" if patents > 5 else "Medium" if patents > 2 else "Low"
        viability = round(0.6 * demand + 0.4 * (10 - patents), 1)
        chart = create_chart(demand, viability)
        market_size = estimate_market_size(idea)
        ai_pivot = get_ai_pivot()

        share_url = report_id = None
        if 'user_id' in session:
            share_id = secrets.token_urlsafe(8)
            db = get_db()
            cur = db.execute('INSERT INTO reports (user_id, idea, viability, demand, risk, chart, created_at, share_id) VALUES (?,?,?,?,?,?,?,?)',
                           (session['user_id'], idea, viability, demand, risk, chart, datetime.now().isoformat(), share_id))
            db.commit()
            report_id = cur.lastrowid
            share_url = f"{request.url_root}share/{share_id}"

        session.update(last_idea=idea, last_demand=demand, last_risk=risk, last_viability=viability, last_chart=chart)

        return render_template('result.html', idea=idea, demand_score=demand, risk_level=risk,
                               viability=viability, chart=chart, market_size=market_size,
                               ai_pivot=ai_pivot, share_url=share_url, report_id=report_id,
                               now_str=datetime.now().strftime('%B %d, %Y'))

    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        if '@' not in email: flash("Valid email!", "error"); return redirect('/register')
        password = ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(12))
        try:
            db = get_db()
            db.execute('INSERT INTO users (email, password, created_at) VALUES (?,?,?)', (email, password, datetime.now().isoformat()))
            db.commit()
            session['user_id'] = db.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone()['id']
            flash(f"Password: {password}", "success")
            return redirect('/')
        except: flash("Email taken", "error"); return redirect('/register')
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = get_db().execute('SELECT id FROM users WHERE email=? AND password=?', (email, password)).fetchone()
        if user: session['user_id'] = user['id']; flash("Logged in", "success"); return redirect('/')
        flash("Wrong login", "error")
    return render_template('login.html')

@app.route('/logout') 
def logout(): session.pop('user_id', None); return redirect('/')

@app.route('/share/<share_id>')
def share(share_id):
    r = get_db().execute('SELECT * FROM reports WHERE share_id=?', (share_id,)).fetchone()
    if not r: return "Not found", 404
    return render_template('result.html', **dict(r), market_size=estimate_market_size(r['idea']), ai_pivot="See original", share_url=request.url)

@app.route('/download_pdf')
def download_pdf():
    idea = session.get('last_idea', 'Idea')
    pdf = generate_pdf(idea, session.get('last_demand',50), session.get('last_risk','Medium'),
                       session.get('last_viability',7.5), session.get('last_chart',create_chart(50,7.5)),
                       estimate_market_size(idea), "Add mobile app")
    return send_file(pdf, as_attachment=True, download_name="report.pdf")

@app.route('/download_pptx/<int:report_id>')
def download_pptx(report_id):
    r = get_db().execute('SELECT * FROM reports WHERE id=?', (report_id,)).fetchone()
    if not r: return "Not found", 404
    return send_file(generate_pptx(r['idea'], r['viability'], r['chart']), as_attachment=True, download_name="pitch.pptx")

@app.route('/compare')
def compare():
    if 'user_id' not in session: return redirect('/login')
    reports = get_db().execute('SELECT * FROM reports WHERE user_id=? ORDER BY id DESC', (session['user_id'],)).fetchall()
    return render_template('compare.html', reports=reports)

@app.route('/compare_result', methods=['POST'])
def compare_result():
    if 'user_id' not in session: return redirect('/login')
    r1 = get_db().execute('SELECT * FROM reports WHERE id=? AND user_id=?', (request.form['idea1'], session['user_id'])).fetchone()
    r2 = get_db().execute('SELECT * FROM reports WHERE id=? AND user_id=?', (request.form['idea2'], session['user_id'])).fetchone()
    if not r1 or not r2 or r1['id'] == r2['id']: flash("Pick 2 ideas", "error"); return redirect('/compare')
    return render_template('compare_result.html', r1=r1, r2=r2)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)