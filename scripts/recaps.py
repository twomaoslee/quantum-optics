"""Build authorized classroom recaps from anonymous, auditable source files."""
from pathlib import Path
from html import escape
import json
import hashlib
from datetime import date
import re
import shutil


def math(tex, display=False):
    tag = 'div' if display else 'span'
    return f'<{tag} class="formula" data-tex="{escape(tex, quote=True)}" data-display="{str(display).lower()}"></{tag}>'


def rich(value):
    pieces = re.split(r'(\\\(.*?\\\)|\$[^$]+\$)', value, flags=re.S)
    return ''.join(math(s[2:-2] if s.startswith('\\(') else s[1:-1])
                   if s.startswith(('\\(', '$')) else escape(s) for s in pieces)


def rich_lines(value):
    return '<br>'.join(rich(line) for line in value.splitlines() if line.strip())


def choice_distribution(question, maximum):
    rounds = question['rounds']
    correct = question['correct']
    summary = []
    for index, result in enumerate(rounds):
        rate = result['correct'] / result['total']
        marker = 'distribution-swatch' + (' distribution-repeat' if index else '')
        summary.append(
            f'<tr><th scope="row"><i class="{marker}" aria-hidden="true"></i>{escape(result["label"])}</th>'
            f'<td>{result["correct"]} / {result["total"]} 人</td><td><strong>{rate:.1%}</strong></td></tr>'
        )
    description = '；'.join(
        f'{result["label"]}，共 {result["total"]} 人提交，' +
        '，'.join(f'{choice} {result["choices"][choice]} 人' for choice, _ in question['options'])
        for result in rounds
    )
    ticks = range(0, maximum + 1, 5)
    labels = ''.join(f'<span style="--level:{tick / maximum:.2%}">{tick}</span>' for tick in ticks)
    grid = ''.join(f'<span style="--level:{tick / maximum:.2%}"></span>' for tick in ticks)
    groups = []
    for choice, _ in question['options']:
        bars = []
        for index, result in enumerate(rounds):
            count = result['choices'][choice]
            bar = 'distribution-bar' + (' distribution-repeat' if index else '')
            bars.append(f'<div class="{bar}" style="--level:{count / maximum:.2%}"><i></i><span>{count}</span></div>')
        group = 'distribution-group'
        mark = ''
        if choice == correct:
            group += ' distribution-correct'
            mark = '<small>正确选项</small>'
        groups.append(
            f'<div class="{group}"><div class="distribution-series">{"".join(bars)}</div>'
            f'<div class="distribution-option"><b>{choice}</b>{mark}</div></div>'
        )
    return f'''<figure class="distribution">
<figcaption><strong>各选项作答人数</strong></figcaption>
<table class="distribution-summary">
<thead><tr><th scope="col">作答轮次</th><th scope="col">答对 / 提交</th><th scope="col">正确率</th></tr></thead>
<tbody>{''.join(summary)}</tbody></table>
<div class="distribution-plot" role="img" aria-label="{escape(f'正确选项 {correct}。{description}', quote=True)}">
<div class="distribution-ticks" aria-hidden="true">{labels}</div>
<div class="distribution-grid" aria-hidden="true">{grid}</div>
<div class="distribution-groups" aria-hidden="true">{"".join(groups)}</div>
</div></figure>'''


def comparison_table(table):
    if not table:
        return ''
    headers = ''.join(f'<th scope="col">{escape(label)}</th>' for label in table['columns'])
    rows = ''.join(f'<tr><th scope="row">{escape(label)}</th>' +
                   ''.join(f'<td>{rich(value)}</td>' for value in values) + '</tr>'
                   for label, *values in table['rows'])
    return (f'<table class="distribution-summary"><caption>{escape(table["caption"])}</caption>'
            f'<thead><tr>{headers}</tr></thead><tbody>{rows}</tbody></table>')


def render(data, editorial, *, include_pdf=True):
    lecture = f'lecture{data["lecture"]:02d}'
    pdf_link = f'<a href="../downloads/{lecture}-slides.pdf">PDF</a>' if include_pdf else ''
    held = date.fromisoformat(data['date'])
    description = editorial.get('description', '第七讲光场量子化课堂答题情况分析：匿名答题统计、AI辅助复盘、关键关系与课后自查。')
    analysis_description = editorial.get('analysis_description')
    if analysis_description is None:
        analysis_description = f'{editorial["analysis_label"]}：{editorial["analysis_scope"]}'
    data_notes = editorial.get('data_notes', [
        '来源为2026年11月2日第七讲课堂导出，选取本次课堂的5轮作答。19为实际提交账号的去重数。原因由学生从预设选项中自选；84次提交中有64次填写原因，15次选择“直觉或猜测”。',
        '第1题的配对比较使用两轮均提交的15个账号，各轮总体分布使用该轮全部提交。AI辅助复盘依据这些记录提出复习建议；建议实施情况和后续学习效果需结合新的作答继续记录。自查题在本页核对，作答不上传服务器。',
    ])
    followup = editorial.get('followup', {
        'heading': '把数态与场测量联系起来',
        'body': '思考题5、6本次没有课堂作答记录，可继续在讲义中完成：比较相对符号对场方差的影响，再用三光子数态检查能量、算符次序和场方差。',
        'links': [['l7-quiz-5', '思考题5：相对符号与场方差 ↗'], ['l7-quiz-6', '思考题6：三光子数态 ↗']],
    })
    followup_links = ''.join(f'<a href="../notes/{lecture}.html#{escape(anchor, quote=True)}">{escape(label)}</a>'
                             for anchor, label in followup['links'])
    sections = []
    overview = []
    max_total = max(r['total'] for q in data['questions'] for r in q['rounds'])
    chart_maximum = (max_total + 4) // 5 * 5
    question_numbers = [int(q['id'].rsplit('-q', 1)[1]) for q in data['questions']]
    navigation_style = ''
    if question_numbers == list(range(1, len(question_numbers) + 1)):
        scope = f'思考题 1—{len(question_numbers)}'
    else:
        scope = '思考题 ' + '、'.join(map(str, question_numbers))
        if len(question_numbers) == 5:
            navigation_style = (
                '<style>@media screen{.section-nav{grid-template-columns:repeat(6,minmax(0,1fr))}}'
                '@media screen and (max-width:480px){.section-nav{grid-template-columns:repeat(3,minmax(0,1fr))}'
                '#overview,#continue,.question-section{scroll-margin-top:116px}}</style>'
            )
    for index, q in zip(question_numbers, data['questions']):
        text = editorial[f'q{index}']
        question = f'思考题{index}'
        multiple_rounds = len(q['rounds']) > 1
        overview_bars = []
        for r in q['rounds']:
            rate = r['correct'] / r['total'] * 100
            label = (f'<span class="sr-only">{question} </span>{escape(r["label"])}'
                     if multiple_rounds else question)
            overview_bars.append(
                f'<a class="overview-bar" href="#q{index}">'
                f'<span class="overview-bar-label">{label}</span>'
                f'<span class="overview-bar-value">{r["correct"]} 人答对 / {r["total"]} 人提交 <b>{rate:.1f}%</b></span>'
                f'<span class="overview-bar-track" aria-hidden="true"><span style="width:{rate:.2f}%"></span></span></a>'
            )
        group_heading = f'<strong>{question}</strong>' if multiple_rounds else ''
        overview.append(f'<li>{group_heading}{"".join(overview_bars)}</li>')
        check_html = ''
        if check := text.get('check'):
            options = ''.join(f'<label><input type="radio" name="check-{index}" value="{letter}" required><span><b>{letter}</b> {rich(option)}</span></label>' for letter, option in zip('ABC', check['options']))
            check_html = f'''<form class="self-check" data-answer="{check['correct']}"><h3>课后自查 {index}</h3><p>{rich(check['stem'])}</p>
<fieldset><legend class="sr-only">选择答案</legend>{options}</fieldset><div class="check-actions"><button class="check-submit" disabled>提交并核对</button><button class="check-reset" type="button" hidden>重新作答</button><span class="check-status" role="status" aria-live="polite">选择后可查看解答</span></div>
<div class="check-feedback" hidden><p><strong>答案 {check['correct']}</strong></p><p>{rich(check['answer'])}</p></div></form>
'''
        notes_anchor = text.get('notes_anchor', f'l7-quiz-{index}')
        notes_label = '回到讲义相关小节' if 'notes_anchor' in text else f'回到讲义思考题 {index}'
        figure = ''
        if q.get('figure'):
            src = escape(q['figure'], quote=True)
            alt = escape(q['figure_alt'], quote=True)
            figure = f'<img src="../classroom/{src}" alt="{alt}" style="display:block;width:100%;height:auto">'
        classroom_options = ''.join(
            f'<li class="choice-label"><b>{choice}</b><span>{rich(label)}</span>'
            + ('<span class="correct-mark">正确选项</span>' if choice == q['correct'] else '')
            + '</li>' for choice, label in q['options']
        )
        sections.append(f'''<section id="q{index}" class="question-section" tabindex="-1" aria-labelledby="q{index}-title">
<div class="section-label">思考题 {index:02d}</div><h2 id="q{index}-title">{escape(text['heading'])}</h2>
<div class="question-columns"><div class="question-text">
<p class="stem">{rich_lines(q['stem'])}</p><div class="question-formulas">{''.join(math(t, True) for t in q['mathLines'])}</div>
{figure}<p class="reference">{rich_lines(q['reference'])}</p>
<ul class="choice-list" aria-label="课堂选项">{classroom_options}</ul>
</div>{choice_distribution(q, chart_maximum)}</div>
<aside class="analysis"><h3>{escape(editorial['analysis_label'])}</h3>{''.join('<p>'+rich(p)+'</p>' for p in text['analysis'])}
<a class="text-link" href="../notes/{lecture}.html#{escape(notes_anchor, quote=True)}">{notes_label} <span aria-hidden="true">↗</span></a></aside>
<div class="key-point"><h3>核对关键关系</h3><p>{rich(text['key'])}</p>{comparison_table(text.get('comparison'))}</div>
{check_html}</section>''')
    findings = editorial['overview']
    points = ''.join(f'<li><h3>{escape(heading)}</h3><p>{rich(body)}</p></li>'
                     for heading, body in findings['points'])
    question_links = ''.join(f'<a href="#q{i}">思考题{i}</a>'
                             for i in question_numbers)
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{escape(description, quote=True)}">
<title>{escape(editorial['title'])} · 量子光学</title><link rel="stylesheet" href="review.css?v=choice-summary"><link rel="stylesheet" href="../classroom/vendor/katex/katex.min.css">
{navigation_style}<script defer src="../classroom/vendor/katex/katex.min.js"></script><script defer src="review.js?v=choice-charts"></script></head><body>
<a class="skip-link" href="#main">跳到正文</a><header><div class="topbar"><a class="brand" href="../index.html"><img src="../assets/csu-logo.png" alt="中南大学"><span>量子光学</span></a><nav aria-label="课程资料"><a href="../notes/{lecture}.html">讲义</a><a href="../slides/{lecture}.html">课件</a>{pdf_link}</nav></div></header>
<main id="main"><section class="opening"><p class="eyebrow">{held.year} 秋季 · {held.month} 月 {held.day} 日</p><h1>{escape(editorial['title'])}</h1><p class="subtitle">{escape(editorial['subtitle'])}</p><p class="intro">{escape(editorial['intro'])}</p>
<ul class="scope"><li>{data['participants']} 个账号参与</li><li>{data['submissions']} 份答案计入统计</li><li>{data['roundCount']} 轮作答</li><li>{scope}</li></ul>
</section>
<nav class="section-nav" aria-label="课堂答题分析目录"><a href="#overview" aria-current="location">总览</a>{question_links}</nav>
<div id="overview" tabindex="-1">
<section class="overview" aria-label="整体分析">
<div><p class="section-label">整体分析</p><h2>{escape(findings['heading'])}</h2><p>{rich(findings['summary'])}</p><ul class="overview-points">{points}</ul></div>
<div class="overview-results"><h3>各题正确率</h3><p class="chart-hint">点击柱条，查看对应题目的分析。</p>
<ul class="overview-bars" aria-label="各题各轮正确率">{''.join(overview)}</ul>
<div class="overview-axis" aria-hidden="true"><span>0%</span><span>50%</span><span>100%</span></div>
<p class="fine">正确率以各轮实际提交人数为分母。每人每轮保留最后一次保存的答案。</p></div>
</section>
<p class="analysis-description">{escape(analysis_description)}</p>
<details class="data-note"><summary>统计与分析说明</summary>{''.join(f'<p>{rich(note)}</p>' for note in data_notes)}</details>
</div>
{''.join(sections)}
<section id="continue" class="continue"><p class="section-label">继续复习</p><h2>{escape(followup['heading'])}</h2><p>{rich(followup['body'])}</p>
<div class="continue-links">{followup_links}</div></section>
</main><footer><span>量子光学 · 中南大学</span><a href="../index.html">返回课程网站 ↑</a></footer></body></html>'''


def sync_recaps(site):
    site = Path(site)
    config = json.loads((site / 'publication.json').read_text())
    for number, entry in config.get('classroom_recaps', {}).items():
        if int(number) not in config['published_lectures']:
            raise ValueError('Classroom recap requires an authorized lecture')
        data = json.loads((site / entry['data']).read_text())
        editorial = json.loads((site / entry['editorial']).read_text())
        release = json.loads((site / entry['acceptance']).read_text())
        required = {'understanding', 'physics', 'data', 'visuals', 'browser_operation'}
        if set(release['dimensions']) != required or any(v != 'passed' for v in release['dimensions'].values()):
            raise ValueError('Classroom recap acceptance is incomplete')
        for relative, expected in release['sources'].items():
            if hashlib.sha256((site / relative).read_bytes()).hexdigest() != expected:
                raise ValueError('Reviewed recap source changed: ' + relative)
        html = render(data, editorial, include_pdf=int(number) in config['published_pdf_lectures'])
        if hashlib.sha256(html.encode()).hexdigest() != release['html_sha256']:
            raise ValueError('Reviewed recap output changed')
        output = site / 'dist' / entry['output']
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(html)
        for name in ['review.css', 'review.js']:
            shutil.copy2(site / 'recaps' / name, output.parent / name)
        home = site / 'dist/index.html'
        text = home.read_text()
        label = escape(editorial['title'])
        pattern = rf'<article class="lecture">(?:(?!</article>).)*href="notes/lecture{int(number):02d}\.html".*?</article>'
        def insert_card(match):
            card = re.sub(r'<a\b[^>]*class="action recap-link"[^>]*>.*?</a>', '', match[0])
            link = (f'<a class="action recap-link" style="grid-column:1/-1" href="{entry["output"]}" '
                    f'target="_blank" rel="noopener">{label}</a>')
            download = card.find('<a class="download"')
            if download != -1:
                return card[:download] + link + card[download:]
            return card.replace('</div></article>', link + '</div></article>')
        text, count = re.subn(pattern, insert_card, text, flags=re.S)
        if count != 1:
            raise ValueError('Recap homepage entry not found')
        home.write_text(text)
        notes = site / f'dist/notes/lecture{int(number):02d}.html'
        text = notes.read_text()
        if anchor := entry.get('notes_recap_anchor'):
            pattern = rf'<section\b[^>]*id="{re.escape(anchor)}"[^>]*>.*?</section>'
            link = (f'<p class="classroom-recap-link"><a href="../{entry["output"]}">{label}</a></p>')
            def insert_notes_link(match):
                section = re.sub(r'<p class="classroom-recap-link">.*?</p>\n?', '', match[0])
                return section.replace('</section>', link + '\n</section>')
            text, count = re.subn(pattern, insert_notes_link, text, flags=re.S)
            if count != 1:
                raise ValueError('Recap notes anchor not found: ' + anchor)
            feedback_links = entry.get('quiz_feedback_links')
            if isinstance(feedback_links, dict):
                recorded = {str(int(q['id'].rsplit('-q', 1)[1])) for q in data['questions']}
                if set(feedback_links) != recorded or len(set(feedback_links.values())) != len(recorded):
                    raise ValueError(f'Invalid quiz feedback mapping in lecture {number}')
                style = ('<!-- quiz-recap:start --><style>.quiz:not(:has(.feedback > *)) + '
                         '.classroom-quiz-recap{display:none}</style><!-- quiz-recap:end -->')
                if style not in text:
                    text = text.replace('<head>', '<head>' + style, 1)
                for question, notes_quiz in feedback_links.items():
                    marker = (f'<p class="classroom-quiz-recap"><a class="quiz-recap" '
                              f'href="../{entry["output"]}#q{question}">查看本次课堂作答分布 ↗</a></p>')
                    pattern = (rf'(<div class="quiz" data-q="{int(notes_quiz)}"></div>)'
                               r'(?:<p class="classroom-quiz-recap">.*?</p>)?')
                    text, count = re.subn(pattern, lambda match: match[1] + marker, text)
                    if count != 1:
                        raise ValueError(f'Missing quiz feedback in lecture {number}: {notes_quiz}')
            elif feedback_links:
                for q in data['questions']:
                    i = int(q['id'].split('q')[-1])
                    marker = f'<a class="quiz-recap" href="../{entry["output"]}#q{i}">查看本次课堂作答分布 ↗</a>'
                    pattern = rf'(<div class="quiz" id="q{i}"[^>]*>(?:(?!<div class="quiz").)*?<div class="feedback"[^>]*>)'
                    text, count = re.subn(pattern + r'(?:<a class="quiz-recap"[^>]*>.*?</a>)?',
                                          lambda m: m[1] + marker, text, flags=re.S)
                    if count != 1:
                        raise ValueError(f'Missing quiz feedback in lecture {number}: {i}')
        else:
            for q in data['questions']:
                i = int(q['id'].split('q')[-1])
                pattern = rf'<form\b[^>]*id="l7-quiz-{i}".*?</form>'
                def insert_quiz(match):
                    form = re.sub(r'<p class="classroom-recap-link">.*?</p>', '', match[0])
                    link = f'<p class="classroom-recap-link"><a style="display:inline-block" href="../{entry["output"]}#q{i}">{label}</a></p>'
                    form, inserted = re.subn(r'(<div\b[^>]*class="quiz-feedback"[^>]*>)', lambda m: m[1] + link, form, count=1)
                    if inserted != 1:
                        raise ValueError(f'Recap feedback container not found: {i}')
                    return form
                text, count = re.subn(pattern, insert_quiz, text, flags=re.S)
                if count != 1:
                    raise ValueError(f'Recap quiz anchor not found: {i}')
        notes.write_text(text)
        search = site / 'dist/notes/search.json'
        if search.exists():
            href = '../' + entry['output']
            items = [item for item in json.loads(search.read_text()) if item.get('href', '').split('#')[0] != href]
            items.append({'objectID': href, 'href': href, 'title': editorial['title'], 'section': '答题概览',
                          'text': editorial['overview']['summary']})
            for q in data['questions']:
                i = int(q['id'].rsplit('-q', 1)[1])
                part = editorial[f'q{i}']
                items.append({'objectID': f'{href}#q{i}', 'href': f'{href}#q{i}', 'title': editorial['title'],
                              'section': f'思考题{i}：' + part['heading'], 'text': ' '.join(part['analysis'])})
            search.write_text(json.dumps(items, ensure_ascii=False))
