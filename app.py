from flask import Flask, render_template, request, jsonify, send_file, abort
from datetime import datetime, timezone
from io import BytesIO, StringIO
import sqlite3, csv, json, os
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether
from reportlab.lib.units import mm

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False
INSTANCE_DIR = os.path.join(os.path.dirname(__file__), 'instance')
os.makedirs(INSTANCE_DIR, exist_ok=True)
DB_PATH = os.path.join(INSTANCE_DIR, 'thero.db')

CATALOG = {
    'cleanse': {'name':'Face wash', 'price':249, 'size':'100 ml', 'benefit':'Daily cleanse'},
    'protect': {'name':'Sunscreen SPF 50', 'price':399, 'size':'50 g', 'benefit':'UV and tan protection'},
    'hydrate': {'name':'Moisturiser', 'price':299, 'size':'60 g', 'benefit':'All-day hydration'},
    'brighten': {'name':'Vitamin C serum', 'price':549, 'size':'30 ml', 'benefit':'Brightening'},
    'treat': {'name':'Clarifying serum', 'price':499, 'size':'30 ml', 'benefit':'Oil and marks'},
    'beard': {'name':'Beard oil', 'price':449, 'size':'30 ml', 'benefit':'Softens and calms itch'},
    'scalp': {'name':'Scalp care', 'price':379, 'size':'200 ml', 'benefit':'Scalp health'}
}

QUESTIONS = [
    {'key':'skin','title':'How does your skin feel by afternoon?','options':{'oily':'Oily','dry':'Dry or tight','combo':'Mixed','sens':'Sensitive'}},
    {'key':'concern','title':'What bothers you most?','options':{'acne':'Pimples and marks','dull':'Dull, tanned skin','oil':'Excess oil','dry':'Dryness','none':'Nothing specific'}},
    {'key':'beard','title':'What is your facial hair situation?','options':{'clean':'Clean shaven','stubble':'Stubble','full':'Full beard'}},
    {'key':'hair','title':'Anything going on with your hair?','options':{'dandruff':'Dandruff or itchy scalp','fall':'Hair fall','none':'All fine'}},
    {'key':'time','title':'How much time will you really give it?','options':{'2':'2 minutes','5':'5 minutes','10':'10 minutes'}},
    {'key':'sun','title':'How much sun do you get?','options':{'out':'Outdoors most of the day','mix':'Some commute and errands','in':'Mostly indoors'}}
]

LABELS = {'oily':'Oily','dry':'Dry or tight','combo':'Mixed','sens':'Sensitive','acne':'Pimples and marks','dull':'Dull, tanned skin','oil':'Excess oil','none':'Nothing specific','clean':'Clean shaven','stubble':'Stubble','full':'Full beard','dandruff':'Dandruff or itchy scalp','fall':'Hair fall','out':'Outdoors most of the day','mix':'Some commute and errands','in':'Mostly indoors'}

CHECKINS = {
    '7': {'ok':'Great. Keep going. Nothing changes. Next check-in on day 21.', 'dry':'If your skin feels dry, simplify the routine and make sure you are using moisturiser. Pause any product that seems to irritate your skin.', 'break':'New breakouts can have different causes. Consider pausing newly introduced active products. If symptoms persist or worsen, speak with a dermatologist.', 'quit':'No judgement. Restart with a small, manageable routine and attach it to a habit you already have.'},
    '21': {'ok':'Strong habit. Keep the routine consistent; only add an extra step if you genuinely need it.', 'some':'Most days is a useful start. Keep the routine simple and choose a reminder that fits your schedule.', 'itch':'Pause products that appear to cause irritation. Reintroduce products one at a time only if your skin settles.', 'quit':'Think about what got in the way: time, texture or results. A simpler two-step routine may be easier to maintain.'},
    '45': {'ok':'Well done on staying consistent. Review which products you have used regularly before considering a reorder.', 'same':'Results vary and can take time. Review consistency and product tolerance; consult a dermatologist if the concern persists.', 'quit':'Restart with a smaller routine if you want to. Your feedback can help make the next version easier to follow.'}
}

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            answers TEXT NOT NULL, routine TEXT NOT NULL, total INTEGER NOT NULL,
            checkins TEXT NOT NULL DEFAULT '{}')''')
init_db()

def build_routine(a):
    steps = []
    sensitive = a.get('skin') == 'sens'
    steps.append({'slot':'AM + PM','name': 'Oil-control gel face wash' if a.get('skin') == 'oily' or a.get('concern') == 'oil' else ('Gentle hydrating face wash' if a.get('skin') in ('dry','sens') else ('Salicylic acid face wash' if a.get('concern') == 'acne' and not sensitive else 'Daily face wash')), 'why':'Mild, gentle cleansing helps remove dirt and oil without over-stripping.','product':'cleanse','priority':10})
    steps.append({'slot':'AM','name':'Sunscreen SPF 50','why':'Daily UV protection helps prevent further sun-related skin damage and dark marks.','product':'protect','priority':9 if a.get('sun') != 'in' else 5})
    steps.append({'slot':'PM','name':'Light gel moisturiser' if a.get('skin') == 'oily' else ('Rich moisturiser' if a.get('skin') == 'dry' or a.get('concern') == 'dry' else 'Everyday moisturiser'),'why':'Moisturiser helps maintain skin hydration and comfort.','product':'hydrate','priority':6 if a.get('skin') == 'oily' else 8})
    if a.get('concern') == 'dull' and not sensitive:
        steps.append({'slot':'AM','name':'Vitamin C serum','why':'A brightening serum may help improve the appearance of dullness. Apply before sunscreen.','product':'brighten','priority':7})
    if a.get('concern') == 'acne' and not sensitive:
        steps.append({'slot':'PM','name':'Niacinamide or salicylic serum','why':'A targeted serum may help with excess oil and the appearance of marks. Start slowly and monitor tolerance.','product':'treat','priority':7})
    if a.get('beard') == 'full':
        steps.append({'slot':'PM','name':'Beard oil','why':'Helps soften beard hair and condition the skin beneath.','product':'beard','priority':7.5})
    if a.get('hair') == 'dandruff':
        steps.append({'slot':'2–3×/week','name':'Anti-dandruff shampoo','why':'Use an appropriate anti-dandruff shampoo as directed on its label.','product':'scalp','priority':7.2})
    if a.get('hair') == 'fall':
        steps.append({'slot':'Weekly','name':'Scalp care serum','why':'A cosmetic scalp-care product is not a treatment for the underlying causes of hair loss.','product':'scalp','priority':6.5})
    steps.sort(key=lambda x: x['priority'], reverse=True)
    limit = 4 if int(a.get('time', 2)) >= 10 else (3 if int(a.get('time', 2)) >= 5 else 2)
    return [{k:v for k,v in s.items() if k != 'priority'} for s in steps[:limit]]

def total_for(routine):
    return sum(CATALOG[s['product']]['price'] for s in routine)

@app.get('/health')
def health():
    return jsonify({'status': 'ok'})

@app.route('/')
def home():
    return render_template('index.html', questions=QUESTIONS, catalog=CATALOG)

@app.post('/api/recommend')
def recommend():
    answers = request.get_json(silent=True) or {}
    required = [q['key'] for q in QUESTIONS]
    if any(answers.get(k) not in QUESTIONS[i]['options'] for i,k in enumerate(required)):
        return jsonify({'error':'Please answer all six questions.'}), 400
    routine = build_routine(answers)
    total = total_for(routine)
    with db() as con:
        cur = con.execute('INSERT INTO sessions(created_at,answers,routine,total) VALUES(?,?,?,?)',
            (datetime.now(timezone.utc).isoformat(), json.dumps(answers), json.dumps(routine), total))
        session_id = cur.lastrowid
    return jsonify({'id':session_id,'answers':answers,'routine':routine,'total':total,'catalog':CATALOG})

@app.post('/api/checkin/<int:session_id>')
def checkin(session_id):
    payload = request.get_json(silent=True) or {}
    day, choice = str(payload.get('day','')), str(payload.get('choice',''))
    if day not in CHECKINS or choice not in CHECKINS[day]:
        return jsonify({'error':'Invalid check-in response.'}), 400
    with db() as con:
        row = con.execute('SELECT checkins FROM sessions WHERE id=?',(session_id,)).fetchone()
        if not row: abort(404)
        values = json.loads(row['checkins'] or '{}')
        values['day'+day] = choice
        con.execute('UPDATE sessions SET checkins=? WHERE id=?',(json.dumps(values),session_id))
    return jsonify({'reply':CHECKINS[day][choice]})

@app.get('/api/insights')
def insights():
    with db() as con:
        rows = con.execute('SELECT answers,routine,total FROM sessions').fetchall()
    concerns = {}
    totals=[]
    for row in rows:
        a=json.loads(row['answers']); concerns[a.get('concern','unknown')]=concerns.get(a.get('concern','unknown'),0)+1; totals.append(row['total'])
    return jsonify({'sessions':len(rows),'concerns':concerns,'average':round(sum(totals)/len(totals)) if totals else 0})

def get_session(session_id):
    with db() as con:
        row = con.execute('SELECT * FROM sessions WHERE id=?',(session_id,)).fetchone()
    if not row: abort(404)
    return row

@app.get('/report/<int:session_id>.pdf')
def pdf_report(session_id):
    row=get_session(session_id); answers=json.loads(row['answers']); routine=json.loads(row['routine'])
    buf=BytesIO(); doc=SimpleDocTemplate(buf,pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=17*mm)
    styles=getSampleStyleSheet(); styles.add(ParagraphStyle(name='Brand',parent=styles['Title'],textColor=colors.HexColor('#0B6B63'),alignment=TA_CENTER,fontSize=22,spaceAfter=4))
    story=[Paragraph('THERŌ ROUTINE REPORT',styles['Brand']),Paragraph('Prepared '+datetime.fromisoformat(row['created_at']).astimezone().strftime('%d %B %Y'),styles['Normal']),Spacer(1,10),Paragraph('Your profile',styles['Heading2'])]
    profile=[[k, LABELS.get(answers.get(v),answers.get(v,''))] for k,v in [('Skin type','skin'),('Main concern','concern'),('Facial hair','beard'),('Hair concern','hair'),('Time available','time'),('Sun exposure','sun')]]
    profile[4][1] += ' minutes'
    t=Table([['Category','Your answer']]+profile,colWidths=[45*mm,115*mm]); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DDEBE8')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#B8C8C5')),('PADDING',(0,0),(-1,-1),7)])); story += [t,Spacer(1,12),Paragraph('Your recommended routine',styles['Heading2'])]
    data=[['When','Step','Product type','Price']]
    for s in routine: data.append([s['slot'],s['name'],CATALOG[s['product']]['name'],'INR '+str(CATALOG[s['product']]['price'])])
    data.append(['','','Estimated total','INR '+str(row['total'])])
    t=Table(data,colWidths=[25*mm,65*mm,45*mm,25*mm],repeatRows=1); t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#DDEBE8')),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#B8C8C5')),('PADDING',(0,0),(-1,-1),6),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('BACKGROUND',(0,-1),(-1,-1),colors.HexColor('#EEF4F2'))])); story.append(t)
    for s in routine:
        story += [Spacer(1,5),Paragraph(f"<b>{s['slot']} · {s['name']}</b><br/>{s['why']}",styles['BodyText'])]
    story += [Spacer(1,12),Paragraph('Check-in milestones',styles['Heading2']),Paragraph('Day 7: Review comfort and product tolerance.<br/>Day 21: Review consistency and whether the routine is manageable.<br/>Day 45: Review progress and decide whether any changes are needed.',styles['BodyText']),Spacer(1,10),Paragraph('Note: Product types and prices are illustrative sample data, not a live product catalogue. This report is for general grooming information and is not medical advice. Consult a qualified dermatologist for persistent skin or hair concerns.',styles['Italic'])]
    doc.build(story); buf.seek(0)
    return send_file(buf,as_attachment=True,download_name=f'thero-routine-report-{session_id}.pdf',mimetype='application/pdf')

@app.get('/report/<int:session_id>.csv')
def csv_report(session_id):
    row=get_session(session_id); routine=json.loads(row['routine']); buf=StringIO(); writer=csv.writer(buf)
    writer.writerow(['Time','Routine step','Product type','Price INR','Size','Reason'])
    for s in routine:
        p=CATALOG[s['product']]; writer.writerow([s['slot'],s['name'],p['name'],p['price'],p['size'],s['why']])
    writer.writerow([]); writer.writerow(['Estimated starter set total','','',row['total']])
    out=BytesIO(buf.getvalue().encode('utf-8-sig'))
    return send_file(out,as_attachment=True,download_name=f'thero-routine-{session_id}.csv',mimetype='text/csv')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
