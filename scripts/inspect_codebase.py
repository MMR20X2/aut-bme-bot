import sys
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

import ast
import os
import builtins

BUILTIN_NAMES = set(dir(builtins))

def check_file(filepath):
    issues = []
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()

    try:
        tree = ast.parse(content, filename=filepath)
    except SyntaxError as e:
        return [f"SYNTAX ERROR at line {e.lineno}, col {e.offset}: {e.msg}"]
    except Exception as e:
        return [f"PARSE ERROR: {e}"]

    # 1. Check duplicate function definitions at module level
    funcs_seen = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in funcs_seen:
                prev_line = funcs_seen[node.name]
                issues.append(f"Duplicate function '{node.name}' defined at line {node.lineno} (previously at line {prev_line})")
            else:
                funcs_seen[node.name] = node.lineno

    # 2. Check for empty except or dangling statements
    for node in ast.walk(tree):
        if isinstance(node, ast.Try):
            for h in node.handlers:
                if len(h.body) == 0:
                    issues.append(f"Empty except handler at line {h.lineno}")

    # 3. Collect module-level defined names
    module_names = set(BUILTIN_NAMES)
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                module_names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module_names.add(node.name)
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name):
                    module_names.add(t.id)
                elif isinstance(t, ast.Tuple):
                    for elt in t.elts:
                        if isinstance(elt, ast.Name):
                            module_names.add(elt.id)
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                module_names.add(node.target.id)

    def extract_targets(target_node):
        names = []
        if isinstance(target_node, ast.Name):
            names.append(target_node.id)
        elif isinstance(target_node, (ast.Tuple, ast.List)):
            for elt in target_node.elts:
                names.extend(extract_targets(elt))
        return names

    # Check each function
    for func in [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        func_scope = set(module_names)
        # Add parameters
        for arg in func.args.args + func.args.kwonlyargs:
            func_scope.add(arg.arg)
        if func.args.vararg:
            func_scope.add(func.args.vararg.arg)
        if func.args.kwarg:
            func_scope.add(func.args.kwarg.arg)

        # Collect local assignments
        for child in ast.walk(func):
            if isinstance(child, ast.Assign):
                for t in child.targets:
                    func_scope.update(extract_targets(t))
            elif isinstance(child, ast.AnnAssign):
                func_scope.update(extract_targets(child.target))
            elif isinstance(child, (ast.For, ast.AsyncFor)):
                func_scope.update(extract_targets(child.target))
            elif isinstance(child, ast.ExceptHandler):
                if child.name:
                    func_scope.add(child.name)
            elif isinstance(child, (ast.With, ast.AsyncWith)):
                for item in child.items:
                    if item.optional_vars:
                        func_scope.update(extract_targets(item.optional_vars))
            elif isinstance(child, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
                for gen in child.generators:
                    func_scope.update(extract_targets(gen.target))
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                func_scope.add(child.name)
            elif isinstance(child, ast.Global):
                func_scope.update(child.names)
            elif isinstance(child, ast.Nonlocal):
                func_scope.update(child.names)

        # Check loads
        for child in ast.walk(func):
            if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
                if child.id not in func_scope:
                    issues.append(f"Potential undefined name '{child.id}' at line {child.lineno} in function '{func.name}'")

    return issues

def main():
    exclude_dirs = {'.venv', 'venv', '__pycache__', '.git', '.idea', 'build', 'dist'}
    all_issues = {}

    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs if d not in exclude_dirs]
        for f in files:
            if f.endswith(".py"):
                path = os.path.normpath(os.path.join(root, f))
                issues = check_file(path)
                if issues:
                    all_issues[path] = issues

    print(f"Scanned files. Files with issues: {len(all_issues)}")
    for path, issues in all_issues.items():
        print(f"\n--- {path} ---")
        for iss in issues:
            print(f"  * {iss}")

if __name__ == "__main__":
    main()
