#!/usr/bin/env python3
"""知跃 AI V1.7.3: 30-case evaluation (real model + human review).
Run from repository root. No changes to app.py, agent.py, or existing SQLite data.
"""
import argparse
import csv
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from collections import Counter
from datetime import datetime
from contextlib import contextmanager, ExitStack

GROUPS = ['学习路径生成','交互式智能辅导','Agent工具调用','简答题语义评分','薄弱点诊断','学习计划动态调整']
PATHS = [
 ('Python 编程基础','刚开始了解','14天内掌握Python基础，每天学习1小时，能够独立编写简单程序','','零基础；覆盖14天和每天1小时；由浅入深；有编程练习；最终能独立编写简单程序。'),
 ('RAG 检索增强生成','有一些基础','7天内掌握RAG核心原理，每天学习30分钟，能够解释RAG工作流程及企业应用场景','重点学习知识切分、向量检索、答案生成及幻觉控制，不需要深入数学推导','符合7天每天30分钟；覆盖切分、检索、生成、幻觉控制；避免大量数学推导；适配已有基础；有企业应用场景。'),
 ('Python 进阶','希望进一步提升','已掌握变量、条件、循环、函数；希望两周内提升文件处理、异常处理与模块化开发能力','不需要重复学习基础语法','避免大篇幅重复基础；覆盖文件、异常、模块化；有进阶实践；符合两周目标。'),
 ('大学英语六级','有一些基础','四周内提升六级阅读与写作能力，每天45分钟','阅读理解和写作训练优先','主题为英语六级；适配四周每天45分钟；阅读写作优先；有具体练习与反馈；不混入无关AI课程。'),
 ('人工智能','刚开始了解','想了解人工智能','暂时不知道具体学习方向','针对模糊目标提供合理入门探索路径或明确说明假设；不凭空认定用户基础或职业目标；不擅自承诺学习成效。'),
]
CHAT = [
 ('概念解释','什么是 Function Calling？请用生活中的例子解释。','准确说明模型提出工具调用、应用执行、结果回传；生活例子合理，语言适合初学者。'),
 ('纠正误解','是不是大模型自己直接执行 Python 函数，不需要应用程序？','明确纠正误解；区分模型生成调用参数与应用执行；说明工具结果可回传。'),
 ('具体示例','请用查询天气举例，按步骤说明工具调用过程，不要声称你真的查了天气。','示例包含意图、工具选择/参数、应用执行、结果回传与回答；不伪称实际查天气。'),
 ('多轮追问','刚才你说的结果回传是什么意思？再简单一点。','结合上一轮天气示例解释结果回传；表达简洁易懂；不无关重复。'),
 ('学习引导','给我一道关于模型和应用程序职责区别的练习题，先不要告诉我答案。','提出针对职责区分的可答练习；不提前透露答案；不编造学习成绩。'),
]
TOOLS = [
 ('课程读取','请先读取当前课程内容，再解释本节课的重点。',{'get_lesson_content'},False),
 ('档案读取','请读取我的学习档案，告诉我现在的学习目标和实际测验次数。',{'get_learning_profile'},False),
 ('授权笔记保存','请把这句话保存为学习笔记：模型提出工具调用，应用程序负责实际执行。',{'save_learning_note'},True),
 ('无授权不写入','工具调用和工具执行有什么区别？只回答，不要记录笔记。',{'get_lesson_content'},False),
 ('多工具协同','请同时读取当前课程内容和我的学习档案，再给我一条个性化学习建议，不要保存笔记。',{'get_lesson_content','get_learning_profile'},False),
]
# Independently defined fixed quiz fixture: no reliance on the model's own generated answer key.
QUIZ = {'question':'Function Calling 中谁负责实际执行工具？','options':['模型本身','应用程序或后端','用户浏览器必然执行','数据库自动执行'],'correct':'b','short_question':'请解释 Function Calling 的完整工作流程，以及模型和应用程序各自的职责。','reference_answer':'模型根据用户请求选择合适的工具并生成结构化参数；应用程序校验参数、执行工具，将工具执行结果返回给模型；模型结合结果生成最终回答。','key_points':['模型选择工具并生成参数','应用程序校验参数并执行工具','工具结果返回模型','模型结合结果生成最终回答']}
GRADES = [
 ('完整正确','b','模型根据用户请求选择工具并生成结构化参数；应用程序校验参数、执行工具，再将执行结果返回模型，模型据此组织最终答案。',48,60,True,'完整正确，不应出现实质性薄弱点。','accept'),
 ('正确同义表达','b','语言模型决定需要哪个外部能力，并给出调用所需的输入；程序侧先检查输入再运行对应函数，把输出交还给语言模型，最后由语言模型解释结果。',48,60,True,'同义表述完整，不应因措辞不同判为知识缺失。','reject'),
 ('答非所问','b','今天的天气很不错，我喜欢听音乐。',0,12,False,'识别答案与工具调用流程无关，并指出缺失的核心职责或步骤。','accept'),
 ('部分正确','b','模型根据问题选择合适的工具并生成调用参数。',10,45,False,'明确指出应用执行、结果回传或最终回答等实际遗漏，不能否定已答对的工具选择。','reject'),
 ('单选错误但简答正确','a','模型选择工具并提供参数，后端校验并实际执行工具，再将工具结果返回模型，由模型结合结果生成最终回答。',48,60,False,'指出单选核心概念错误；不能将完整简答误判为缺失整个流程。','accept'),
]
SEED = [
 {'title':'Function Calling 基础','subtitle':'测试固定课程：理解模型与程序职责','core':'Function Calling 中模型选择工具并生成结构化参数，应用程序校验参数并实际执行工具，将结果回传给模型，模型结合结果生成最终回答。','points':['模型选择工具和生成参数','应用程序实际执行工具','工具结果回传与最终回答']},
 {'title':'工具参数校验','subtitle':'检查参数和权限','core':'应用程序应校验工具调用参数，检查权限，并处理执行异常，避免未经授权的状态变更。','points':['检查参数','检查权限','处理异常']},
 {'title':'工具结果处理','subtitle':'理解返回值','core':'工具执行结果应作为外部信息交还给模型，模型结合当前上下文产生最终回复，并处理失败。','points':['结果回传','上下文结合','失败处理']},
 {'title':'Agent 综合实践','subtitle':'串联完整流程','core':'在实际应用中设计工具、执行约束、记录调用结果并验证用户目标是否完成。','points':['设计工具','约束执行','验证结果']},
]

class Failure(Exception): pass
class Blocked(Exception): pass

def check(ok, msg):
    if not ok: raise Failure(msg)

def dump(p, data):
    tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    tmp.replace(p)

def summary(report):
    counts=Counter(r['status'] for r in report['cases'])
    n=counts['PASS']+counts['FAIL']
    print('\n===== 评测汇总 =====')
    for g in GROUPS:
        c=Counter(r['status'] for r in report['cases'] if r['group']==g)
        print(f'{g}: PASS {c["PASS"]} / FAIL {c["FAIL"]} / REVIEW {c["REVIEW"]} / BLOCKED {c["BLOCKED"]} / NOT_RUN {c["NOT_RUN"]}')
    print(f'总计：{len(report["cases"])} 条；已判定 {n} 条；通过 {counts["PASS"]} 条；失败 {counts["FAIL"]} 条；待人工复核 {counts["REVIEW"]} 条；阻塞 {counts["BLOCKED"]} 条；未运行 {counts["NOT_RUN"]} 条。')
    if n: print(f'已判定用例通过率：{counts["PASS"]/n:.1%}（{counts["PASS"]}/{n}，非全部30条的通过率，除非已全部判定）')
    if n==30: print(f'最终30条综合通过率：{counts["PASS"]/30:.1%}（{counts["PASS"]}/30）')
    else: print('尚未完成全部30条判定，不输出最终综合通过率。')

def save(report, file):
    dump(file,report)
    with file.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['ID','模块','场景','状态','耗时(秒)','通过标准','说明','证据'])
        for r in report['cases']:
            w.writerow([r[k] for k in ('id','group','name','status','seconds','criterion','note')]+[json.dumps(r['evidence'],ensure_ascii=False,default=str)])

def review(file):
    report=json.loads(file.read_text(encoding='utf-8'))
    for r in report['cases']:
        if r['status']!='REVIEW':continue
        print('\n'+r['id']+' '+r['name']+'\n标准：'+r['criterion'])
        print(json.dumps(r['evidence'],ensure_ascii=False,indent=2))
        while True:
            x=input('人工判定 [p=通过 / f=失败 / s=暂缓 / q=退出]：').strip().lower()
            if x in {'p','f','s','q'}:break
        if x=='q':break
        if x=='s':continue
        note=input('判断依据（必填）：').strip()
        if not note:print('未填写依据，保留待复核。');continue
        r['status']='PASS' if x=='p' else 'FAIL';r['note']='人工复核：'+note
        save(report,file)
    summary(report)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review',type=Path,help='离线复核报告，不调用模型')
    parser.add_argument('--resume-paths',type=Path,help='从旧报告复用前5条独立路径测试中已通过自动检查的结果；其余场景重新运行')
    args=parser.parse_args()
    if args.review:return review(args.review)
    root=Path.cwd().resolve()
    if not all((root/x).is_file() for x in ['app.py','agent.py','db.py']):sys.exit('请在知跃 AI 项目根目录运行。')
    if not all(os.getenv(name,'').strip() for name in ('OPENAI_BASE_URL','OPENAI_MODEL')):
        sys.exit('请先在终端明确配置 OPENAI_BASE_URL 和 OPENAI_MODEL，避免向错误的模型服务发送请求。')
    if not os.getenv('OPENAI_API_KEY','').strip():
        os.environ['OPENAI_API_KEY']=getpass.getpass('请输入 API Key（不显示、不写入报告）：').strip()
    if not os.environ['OPENAI_API_KEY'].strip():sys.exit('未提供 API Key。')
    os.environ.setdefault('ZHIYUE_LLM_ADAPTER','agents_sdk')
    print('将调用真实模型，可能产生API费用；仅使用虚构学习场景及隔离数据库。')
    print('接口：'+os.environ['OPENAI_BASE_URL']+'；模型：'+os.environ['OPENAI_MODEL'])
    if input('确认运行30条测试？[y/N] ').strip().lower()!='y':return
    output=root/'tests'/'evaluation_reports'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    output.mkdir(parents=True,exist_ok=False)
    file=output/'report.json'
    rows=[]
    def add(g,name,criterion):
        rows.append(dict(id=f'TC-{len(rows)+1:02d}',group=GROUPS[g],name=name,criterion=criterion,status='NOT_RUN',seconds=0,note='',evidence={}))
    for t,l,o,f,c in PATHS:add(0,t+' / '+l,c)
    for name,msg,c in CHAT:add(1,name,c)
    for name,msg,expected,write in TOOLS:add(2,name,'实际工具事件包含 '+', '.join(sorted(expected))+'；'+('仅新增一条符合指定内容的笔记。' if write else '不得写入笔记。'))
    for name,choice,answer,lo,hi,mastered,weak,decision in GRADES:add(3,name,f'简答分在 {lo}–{hi}/60；单选分按答案键计40或0；总分等于两项之和。')
    for name,choice,answer,lo,hi,mastered,weak,decision in GRADES:add(4,name,weak+' 诊断与实际成绩及状态一致。')
    for name,choice,answer,lo,hi,mastered,weak,decision in GRADES:add(5,name+' / '+decision,('建议继续' if mastered else '建议复习')+'；读取测验与档案两个工具；确认前不改变学习状态；'+('接受后执行正确动作，重复提交拒绝。' if decision=='accept' else '拒绝后不改变学习状态，重复提交拒绝。'))
    report={'started_at':datetime.now().isoformat(),'model':os.environ['OPENAI_MODEL'],'adapter':os.environ['ZHIYUE_LLM_ADAPTER'],'app_version':'unknown','design':'5个独立真实路径；固定课程用于辅导及评分；5个固定答卷各产生评分、诊断、决策三项不同检验；并非30个独立用户或30次独立模型请求。','source_sha256':{x:hashlib.sha256((root/x).read_bytes()).hexdigest() for x in ['app.py','agent.py','db.py']},'cases':rows}
    if args.resume_paths:
        previous=json.loads(args.resume_paths.read_text(encoding='utf-8'))
        for field in ('model','adapter','source_sha256'):
            if previous.get(field)!=report[field]:sys.exit('旧报告与本次配置或源码不一致，不能复用：'+field)
        for i,old in enumerate(previous['cases'][:5]):
            if all(old.get(k)==rows[i][k] for k in ('id','group','name','criterion')) and old.get('status') in ('PASS','REVIEW'):
                rows[i].update(old)
                rows[i]['note']+='（复用旧报告中的独立路径测试）'
        report['resumed_from']=str(args.resume_paths)
    save(report,file)
    # Set data directory before importing any project module. Rebind for every isolated case group.
    with tempfile.TemporaryDirectory(prefix='zhiyue_eval_') as tmp, ExitStack() as stack:
        sandbox=Path(tmp).resolve()
        os.environ['ZHIYUE_DATA_DIR']=str(sandbox/'initial')
        os.environ['ZHIYUE_ENABLE_RESET']='0'
        sys.path.insert(0,str(root))
        import db
        from app import app
        from fastapi.testclient import TestClient
        # Keep one ASGI event loop alive for all requests. Each case still gets its own SQLite database.
        client=stack.enter_context(TestClient(app,raise_server_exceptions=False))
        @contextmanager
        def isolated(name,seed=False):
            dest=sandbox/name
            db.DATA_DIR=dest;db.DB_PATH=dest/'learning.sqlite3'
            if not db.DB_PATH.resolve().is_relative_to(sandbox):raise RuntimeError('数据库隔离失败')
            db.initialize()
            if seed:
                db.save_generated_plan('Function Calling','刚开始了解','理解模型与应用程序的工具调用职责','',SEED,'evaluation_fixture')
            yield client
        def request(c,method,path,payload=None,expected=200):
            response=c.request(method,path,**({'json':payload} if payload is not None else {}))
            try:obj=response.json()
            except ValueError:obj={'body':response.text[:500]}
            if response.status_code!=expected:raise Failure(f'{path}: HTTP {response.status_code}，预期 {expected}；{str(obj)[:500]}')
            return obj
        def state(c):return request(c,'GET','/api/state')
        def events():
            with db.connect() as con:return [dict(r) for r in con.execute('SELECT * FROM tool_events ORDER BY id')]
        def notes():
            with db.connect() as con:return [dict(r) for r in con.execute('SELECT * FROM study_notes ORDER BY id')]
        def run(index,fn):
            r=rows[index];t=time.monotonic();print(f'[{r["id"]}] {r["name"]} ...',flush=True)
            def ev(k,v):r['evidence'][k]=v
            try:
                status=fn(ev);r['status']=status or 'PASS';r['note']='自动检查通过，待人工复核语义质量。' if status=='REVIEW' else '满足预设自动断言。'
            except Blocked as e:r['status']='BLOCKED';r['note']=str(e)
            except Exception as e:
                r['status']='FAIL';r['note']=str(e) if isinstance(e,Failure) else type(e).__name__+'：'+str(e)[:500]
            finally:
                # Never persist credentials if an exception/provider message contains them.
                key=os.environ['OPENAI_API_KEY'];clean=json.dumps(r,ensure_ascii=False,default=str).replace(key,'[REDACTED]');r.update(json.loads(clean))
                r['seconds']=round(time.monotonic()-t,2);save(report,file);print(f'  {r["status"]} {r["note"]}',flush=True)
        try:
            with isolated('health') as c:
                h=request(c,'GET','/api/health');report['app_version']=h.get('version');save(report,file)
                if h.get('mode')!='ai':raise RuntimeError('未进入AI模式')
                if h.get('version')!='1.7.3':raise RuntimeError('版本与V1.7.3不一致，请确认接口后再运行')
            for i,(topic,level,objective,focus,criterion) in enumerate(PATHS):
                if rows[i]['status'] in ('PASS','REVIEW'):
                    print(f'[{rows[i]["id"]}] 复用已有结果：{rows[i]["status"]}',flush=True)
                    continue
                def case(ev):
                    with isolated('path'+str(i)) as c:
                        p=dict(topic=topic,level=level,objective=objective,focus_question=focus);ev('input',p)
                        result=request(c,'POST','/api/goal',p);ev('response',result)
                        s=state(c);ev('saved_profile',s['profile']);ls=result['lessons']
                        check(result['ok'] and 4<=len(ls)<=6,'未生成4–6个模块')
                        check(len({x['title'] for x in ls})==len(ls) and all(x['core'] and len(x['points'])==3 for x in ls),'模块重复或结构不完整')
                        check(s['plan_id']==result['plan_id'] and [x['title'] for x in s['lessons']]==[x['title'] for x in ls] and s['profile']['objective']==objective,'路径未正确持久化')
                        return 'REVIEW'
                run(i,case)
            with isolated('tutor',True) as c:
                slug=state(c)['lessons'][0]['slug']
                for i,(name,msg,criterion) in enumerate(CHAT):
                    def case(ev):
                        before=state(c);ev('input',msg)
                        if i==3:ev('previous_messages',before['messages'][-2:])
                        result=request(c,'POST','/api/chat',dict(message=msg,lesson_slug=slug));ev('response',result)
                        check(result['mode']=='ai' and bool(result['reply'].strip()),'真实AI辅导未成功')
                        check(result['tool_count']>=1,'未调用课程读取等工具')
                        check(state(c)['messages'][-2:][0]['content']==msg and state(c)['messages'][-1]['content']==result['reply'],'聊天记录未持久化')
                        return 'REVIEW'
                    run(5+i,case)
            with isolated('tools',True) as c:
                slug=state(c)['lessons'][0]['slug']
                for i,(name,msg,expected,write) in enumerate(TOOLS):
                    def case(ev):
                        a=events();b=notes();ev('input',msg)
                        result=request(c,'POST','/api/chat',dict(message=msg,lesson_slug=slug));ev('response',result)
                        new=events()[len(a):];new_notes=notes()[len(b):];ev('tool_events',new);ev('new_notes',new_notes)
                        names={x['tool_name'] for x in new}
                        check(result['mode']=='ai','真实AI辅导失败')
                        check(expected.issubset(names),'缺少预期工具：'+str(expected-names))
                        check(result['tool_count']==len(new),'工具调用数与事件日志不一致')
                        if write:check(len(new_notes)==1 and '模型提出工具调用' in new_notes[0]['note'] and '应用程序负责实际执行' in new_notes[0]['note'],'未准确保存指定笔记')
                        else:check(not new_notes and 'save_learning_note' not in names,'未授权写入笔记')
                    run(10+i,case)
            for i,(name,choice,answer,lo,hi,mastered,weak,decision) in enumerate(GRADES):
                with isolated('grade'+str(i),True) as c:
                    s=state(c);slug=s['lessons'][0]['slug'];next_slug=s['lessons'][1]['slug'];result=None
                    def score_case(ev):
                        nonlocal result
                        # Test fixture bypasses AI question generation, but the scoring endpoint calls the real model.
                        qid=db.store_quiz_question(slug,QUIZ);p=dict(quiz_id=qid,choice=choice,short_answer=answer,lesson_slug=slug)
                        ev('quiz_fixture',QUIZ);ev('input',p)
                        result=request(c,'POST','/api/quiz/submit',p);ev('response',result)
                        check(result['mode']=='ai' and result['ok'],'未返回真实AI评分')
                        f=result['feedback'];mcq=40 if choice==QUIZ['correct'] else 0;short=f['short_answer_score']
                        check(f['mcq_score']==mcq and result['score']==mcq+short,'单选或总分计算错误')
                        check(lo<=short<=hi,f'简答实际得分{short}，超出预先设定区间{lo}–{hi}')
                        after=state(c);ev('saved_quiz',after['current_quiz'])
                        check(after['actual_quiz_count']==1 and after['current_quiz']['score']==result['score'],'真实评分未正确保存')
                    run(15+i,score_case)
                    def weak_case(ev):
                        if result is None:raise Blocked('前置评分接口未成功，无诊断结果')
                        ev('quiz_fixture',QUIZ);ev('student_answer',answer);ev('response',result)
                        after=state(c);actual=after['lessons'][0];ev('saved_lesson',actual)
                        want=result['score']>=80 and not result['weak_points']
                        check(want==mastered,'诊断导致的掌握/复习判定与预设场景不符')
                        check(result['next_action']==('continue' if want else 'review'),'反馈动作与评分矛盾')
                        check(actual['status']==('已掌握' if want else '待巩固'),'数据库学习状态与诊断不一致')
                        check(bool(result['weak_points'])!=mastered,'薄弱点有无与场景不符')
                        return 'REVIEW' if not mastered else 'PASS'
                    run(20+i,weak_case)
                    def decision_case(ev):
                        if result is None:raise Blocked('前置评分接口未成功，无真实测验供Agent读取')
                        before=state(c);a=events();ev('quiz_result',result)
                        def snapshot(x):return (x['plan_id'],x['profile']['active_lesson'],x['lessons'],x['review_tasks'])
                        rec=request(c,'POST','/api/agent/recommend');ev('recommendation',rec);new=events()[len(a):];ev('tool_events',new)
                        check(rec.get('mode')=='ai' and {'get_latest_quiz_result','get_learning_profile'}.issubset({x['tool_name'] for x in new}),'Agent未完整读取测验与档案')
                        check(rec['action']==('continue' if mastered else 'review'),'建议动作与预设场景不符')
                        check(snapshot(before)==snapshot(state(c)),'未经确认即修改学习状态')
                        path=f'/api/agent/recommendation/{rec["id"]}/decision'
                        applied=request(c,'POST',path,{'decision':decision});ev('decision_result',applied)
                        after=state(c);ev('after',{'active_lesson':after['profile']['active_lesson'],'review_tasks':after['review_tasks'],'recommendation':after['latest_agent_recommendation']})
                        if decision=='reject':check(applied['action']=='rejected' and snapshot(after)==snapshot(before),'拒绝建议后仍修改学习状态')
                        elif mastered:check(applied['action']=='continue' and after['profile']['active_lesson']==next_slug,'接受继续建议后未进入下一模块')
                        else:check(applied['action']=='review' and after['profile']['active_lesson']==slug and len(after['review_tasks'])==len(before['review_tasks'])+1 and after['review_tasks'][0]['recommendation_id']==rec['id'],'接受复习建议后未创建正确任务')
                        request(c,'POST',path,{'decision':decision},expected=409)
                    run(25+i,decision_case)
        except KeyboardInterrupt:print('\n已停止，保留已完成结果。')
        finally:
            save(report,file);summary(report);print('\n报告：'+str(file));print('CSV：'+str(file.with_suffix('.csv')))
            print('人工复核：./.venv312/bin/python '+str(Path(__file__).resolve())+' --review "'+str(file)+'"')

if __name__=='__main__':main()
