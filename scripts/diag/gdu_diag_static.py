# -*- coding: utf-8 -*-
"""诊断6: 静态代码缺陷扫描(不改文件, 只报告)"""
import ast, os, sys, json, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # scripts/diag/ 下
SC = os.path.join(ROOT, 'scripts')
issues = []

for fn in sorted(os.listdir(SC)):
    if not fn.endswith('.py') or fn.startswith('gdu_diag'):
        continue
    path = os.path.join(SC, fn)
    src = open(path, encoding='utf-8-sig').read()
    try:
        tree = ast.parse(src)
    except SyntaxError as ex:
        issues.append(('SYNTAX', fn, ex.lineno, str(ex)))
        continue
    # 1) 重复定义的顶层函数
    seen = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if node.name in seen:
                issues.append(('DUP-DEF', fn, node.lineno,
                               '%s 已在第 %d 行定义过' % (node.name, seen[node.name])))
            seen[node.name] = node.lineno
    # 2) 未定义变量引用(粗粒度: 同一函数内赋值前使用)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assigned = set()
            for a in ast.walk(node):
                if isinstance(a, ast.Assign):
                    for t in a.targets:
                        if isinstance(t, ast.Name):
                            assigned.add(t.id)
                elif isinstance(a, (ast.For,)):
                    if isinstance(a.target, ast.Name):
                        assigned.add(a.target.id)
                elif isinstance(a, (ast.With,)):
                    for it in a.items:
                        if it.optional_vars and isinstance(it.optional_vars, ast.Name):
                            assigned.add(it.optional_vars.id)
                elif isinstance(a, ast.arg):
                    assigned.add(a.arg)
            for a in ast.walk(node):
                if isinstance(a, ast.Name) and isinstance(a.ctx, ast.Load):
                    if a.id not in assigned and a.id not in dir(__builtins__) \
                            and not a.id.startswith('_'):
                        pass  # 太多噪音, 跳过
    # 3) open() 未指定 encoding(排除 PIL.Image.open / urllib urlopen / 二进制读)
    # 注: 正则只匹配单行且不含嵌套括号, 形如 `open(os.path.join(...),\n  encoding='utf-8')`
    # 的多行写法会漏判 —— 用 ast 精确判定(见下)。
    import ast as _ast
    for node in _ast.walk(tree):
        if not isinstance(node, _ast.Call):
            continue
        func = node.func
        if not (isinstance(func, _ast.Name) and func.id == 'open'):
            continue
        kw = {k.arg for k in node.keywords}
        if 'encoding' in kw:
            continue
        if len(node.args) >= 2 and isinstance(node.args[1], _ast.Constant) \
                and node.args[1].value in ('rb', 'wb', 'ab'):
            continue
        issues.append(('OPEN-NO-ENC', os.path.basename(path), node.lineno,
                       'open() 缺 encoding'))
    # 4) print 里 % 格式化参数个数不匹配
    for m in re.finditer(r"'[^'\n]*'(?:\s*%\s*[^)\n,]+)", src):
        pass
    # 5) 硬编码坐标(>3个连续数字小数点) 里出现旧田径场/旧南门坐标
    for m in re.finditer(r'\(\s*-453\.3|\(\s*-841\.7|\(\s*184\.0,\s*-529', src):
        ln = src[:m.start()].count('\n') + 1
        issues.append(('STALE-COORD', fn, ln, m.group(0)))
    # 6) TODO/FIXME/XXX/待核实(属计划内标注, 不算缺陷, 仅盘点)
    for m in re.finditer(r'(?i)(todo|fixme|xxx|待核实|待补)', src):
        ln = src[:m.start()].count('\n') + 1
        line = src.split('\n')[ln - 1].strip()
        issues.append(('MARKER', fn, ln, line[:70]))

for k, f, ln, msg in issues:
    print('%-14s %-26s L%-5d %s' % (k, f, ln, msg))
print()
print('total issues:', len(issues))
