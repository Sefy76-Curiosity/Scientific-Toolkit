"""
Classification Engine for Basalt Provenance Triage Toolkit v10.2
Dynamically loads classification schemes from JSON files
Derived fields loaded from engines/derived_fields.json

*** READ-ONLY VERSION ***
Does not modify input samples.
FIXED: Replaced eval() with safe formula parser
"""

import json
import re
import operator
from pathlib import Path
from typing import Dict, List, Any, Tuple, Optional

try:
    from engines.name_sort import name_sort_key
except ImportError:      # engine used on its own
    from name_sort import name_sort_key


# Lazy pandas import — loaded once, avoids repeated import overhead
try:
    import pandas as _pd
except ImportError:
    _pd = None


class SafeFormulaEvaluator:
    """
    Safely evaluate mathematical formulas without using eval()
    Supports basic arithmetic operations: +, -, *, /, **, sqrt, log, etc.
    """

    # Allowed functions mapped to safe implementations
    FUNCTIONS = {
        'sqrt': lambda x: x ** 0.5,
        'log': lambda x: __import__('math').log(x),
        'log10': lambda x: __import__('math').log10(x),
        'exp': lambda x: __import__('math').exp(x),
        'abs': abs,
        'min': min,
        'max': max,
    }

    # Allowed operators
    OPERATORS = {
        '+': operator.add,
        '-': operator.sub,
        '*': operator.mul,
        '/': operator.truediv,
        '**': operator.pow,
    }

    # Token pattern: numbers, identifiers, operators, parentheses
    TOKEN_PATTERN = re.compile(
        r'(\d+\.?\d*|\b[a-zA-Z_][a-zA-Z0-9_]*\b|[+\-*/()]|:=|<=|>=|==|!=)'
    )

    @classmethod
    def evaluate(cls, formula: str, variables: Dict[str, float]) -> float:
        """
        Safely evaluate a formula with given variables
        Raises ValueError if formula is unsafe or invalid
        """
        # Remove all whitespace
        formula = formula.replace(' ', '')

        # Tokenize
        tokens = cls._tokenize(formula)

        # Validate tokens
        cls._validate_tokens(tokens)

        # Parse and evaluate
        result = cls._parse_expression(tokens, variables)

        return result

    @classmethod
    def _tokenize(cls, formula: str) -> List[str]:
        """Split formula into tokens"""
        tokens = []
        current = ''

        i = 0
        while i < len(formula):
            c = formula[i]

            if c in '+-*/()':
                if current:
                    tokens.append(current)
                    current = ''
                # Check for ** (exponentiation) before emitting a lone *
                if c == '*' and i + 1 < len(formula) and formula[i + 1] == '*':
                    tokens.append('**')
                    i += 2
                    continue
                else:
                    tokens.append(c)
            else:
                current += c
            i += 1

        if current:
            tokens.append(current)

        return tokens

    @classmethod
    def _validate_tokens(cls, tokens: List[str]):
        """Check for unsafe tokens"""
        for token in tokens:
            # Check for function calls
            if token in cls.FUNCTIONS:
                continue

            # Check for numbers
            try:
                float(token)
                continue
            except ValueError:
                pass

            # Check for variables (letters, underscores)
            if token.isidentifier():
                continue

            # Check for operators
            if token in cls.OPERATORS or token in '()':
                continue

            # Anything else is unsafe
            raise ValueError(f"Unsafe token in formula: '{token}'")

    @classmethod
    def _parse_expression(cls, tokens: List[str], variables: Dict[str, float]) -> float:
        """
        Simple recursive descent parser for expressions
        Grammar:
        expr   ::= term { ('+'|'-') term }
        term   ::= factor { ('*'|'/') factor }
        factor ::= number | variable | '(' expr ')' | function '(' expr ')'
        """
        pos = 0

        def parse_expr():
            nonlocal pos
            value = parse_term()

            while pos < len(tokens) and tokens[pos] in ('+', '-'):
                op = tokens[pos]
                pos += 1
                right = parse_term()

                if op == '+':
                    value = cls.OPERATORS['+'](value, right)
                else:  # '-'
                    value = cls.OPERATORS['-'](value, right)

            return value

        def parse_term():
            nonlocal pos
            value = parse_power()

            while pos < len(tokens) and tokens[pos] in ('*', '/'):
                op = tokens[pos]
                pos += 1
                right = parse_power()

                if op == '*':
                    value = cls.OPERATORS['*'](value, right)
                else:  # '/'
                    if right == 0:
                        raise ValueError("Division by zero")
                    value = cls.OPERATORS['/'](value, right)

            return value

        def parse_power():
            """Right-associative exponentiation: 2**3**2 == 2**(3**2) == 512"""
            nonlocal pos
            base = parse_factor()

            if pos < len(tokens) and tokens[pos] == '**':
                pos += 1
                # Right-associative: recurse into parse_power (not parse_factor)
                exp = parse_power()
                return cls.OPERATORS['**'](base, exp)

            return base

        def parse_factor():
            nonlocal pos
            token = tokens[pos]

            # Function call
            if token in cls.FUNCTIONS and pos + 2 < len(tokens) and tokens[pos + 1] == '(':
                func_name = token
                pos += 2  # Skip function name and '('
                arg = parse_expr()

                if pos >= len(tokens) or tokens[pos] != ')':
                    raise ValueError(f"Missing closing parenthesis for function {func_name}")
                pos += 1  # Skip ')'

                return cls.FUNCTIONS[func_name](arg)

            # Parenthesized expression
            if token == '(':
                pos += 1
                value = parse_expr()

                if pos >= len(tokens) or tokens[pos] != ')':
                    raise ValueError("Missing closing parenthesis")
                pos += 1
                return value

            # Number
            try:
                value = float(token)
                pos += 1
                return value
            except ValueError:
                pass

            # Variable
            if token.isidentifier():
                if token not in variables:
                    raise ValueError(f"Unknown variable: '{token}'")
                value = variables[token]
                pos += 1
                return value

            raise ValueError(f"Unexpected token: '{token}'")

        pos = 0
        result = parse_expr()

        if pos < len(tokens):
            raise ValueError(f"Unexpected tokens at end: {tokens[pos:]}")

        return result


class ClassificationEngine:
    """
    Dynamic classification engine that loads schemes from JSON files
    """

    DEBUG = False  # Set to True to enable verbose classification logging

    def _log(self, msg):
        """Internal debug logger — only prints when DEBUG is True."""
        if self.DEBUG:
            print(msg)

    def __init__(self, schemes_dir: str = None):
        """Initialize classification engine"""
        if schemes_dir is None:
            # Default to engines/classification/
            base_dir = Path(__file__).parent
            schemes_dir = base_dir / "classification"  # Look in classification subfolder
        self.schemes_dir = Path(schemes_dir)

        self.schemes: Dict[str, Dict[str, Any]] = {}

        # Load derived fields from parent directory
        self.derived_fields_path = Path(__file__).parent / "derived_fields.json"
        self.derived_fields = self._load_derived_fields()

        self.load_all_schemes()

    def _load_derived_fields(self) -> Dict[str, Any]:
        """Load and validate derived field calculations from JSON"""
        if not self.derived_fields_path.exists():
            print(f"⚠️ Derived fields file not found: {self.derived_fields_path}")
            return {"fields": []}

        try:
            with open(self.derived_fields_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 🔐 Validate formulas
            fields = data.get('fields', [])
            valid_fields = []

            for field in fields:
                formula = field.get('formula', '')
                requires = field.get('requires', [])

                # Skip if formula is missing
                if not formula or not requires:
                    continue

                # Test the formula with dummy values to ensure it's safe
                try:
                    test_vars = {req: 1.0 for req in requires}
                    SafeFormulaEvaluator.evaluate(formula, test_vars)
                    valid_fields.append(field)
                except Exception as e:
                    print(f"⚠️ Invalid formula in field '{field.get('name')}': {e}")

            data['fields'] = valid_fields
            print(f"✅ Loaded {len(valid_fields)} validated derived field calculators")
            return data
        except Exception as e:
            print(f"⚠️ Error loading derived fields: {e}")
            return {"fields": []}

    def load_all_schemes(self):
        """Auto-discover and load all JSON classification schemes from
        the classification/ directory."""
        self.schemes = {}

        if not self.schemes_dir.exists():
            print(f"⚠️ Classification schemes directory not found: {self.schemes_dir}")
            return

        # Find all JSON files (except _TEMPLATE.json)
        json_files = [f for f in self.schemes_dir.glob("*.json")
                      if not f.name.startswith('_')]

        for json_file in json_files:
            try:
                scheme = self.load_scheme(json_file)
                if scheme:
                    scheme_id = json_file.stem  # filename without .json
                    self.schemes[scheme_id] = scheme
                    print(f"✅ Loaded classification scheme: {scheme['scheme_name']}")
            except Exception as e:
                print(f"⚠️ Error loading {json_file.name}: {e}")

        print(f"\n📊 Total schemes loaded: {len(self.schemes)}")

    def load_scheme(self, filepath: Path) -> Optional[Dict[str, Any]]:
        """Load and validate a single classification scheme"""
        with open(filepath, 'r', encoding='utf-8') as f:
            scheme = json.load(f)

        # Validate required fields
        required = ['scheme_name', 'version', 'classifications', 'requires_fields']
        for field in required:
            if field not in scheme:
                raise ValueError(f"Missing required field: {field}")

        return scheme

    def get_available_schemes(self) -> List[Dict[str, str]]:
        """Get list of available classification schemes"""
        schemes_list: List[Dict[str, str]] = []
        for scheme_id, scheme in self.schemes.items():
            schemes_list.append({
                'id': scheme_id,
                'name': scheme['scheme_name'],
                'description': scheme.get('description', ''),
                'icon': scheme.get('icon', '📊'),
                'version': scheme.get('version', '1.0'),
                'field': scheme.get('field', 'General'),
                'category': scheme.get('category', ''),
            })
        # By name (not by file-load order), so every list built from this one agrees
        schemes_list.sort(key=lambda s: name_sort_key(s['name']))
        return schemes_list

    def _normalize_sample(self, sample: Any) -> Optional[Dict[str, Any]]:
        """
        Internal helper: ensure sample is a dict.
        Accepts plain dict or pandas Series; rejects everything else.
        """
        if _pd is not None and isinstance(sample, _pd.Series):
            return sample.to_dict()

        if isinstance(sample, dict):
            return sample

        # Anything else is invalid for this engine
        return None

    def _compute_derived_fields(self, sample: Dict) -> Dict:
        """
        Compute all derived fields needed for classification schemes
        Loads formulas from derived_fields.json
        Uses safe evaluator instead of eval()
        """
        fields = self.derived_fields.get('fields', [])
        derived = {}

        for field_def in fields:
            field_name = field_def.get('name')
            requires = field_def.get('requires', [])
            formula = field_def.get('formula', '')

            # Skip if formula is missing
            if not formula or not requires:
                continue

            # Check if we have all required fields
            if all(req in sample for req in requires):
                try:
                    # Build evaluation context with required values
                    eval_context = {}
                    for req in requires:
                        try:
                            eval_context[req] = float(sample[req])
                        except (ValueError, TypeError):
                            eval_context[req] = 0.0

                    # 🔐 SAFELY evaluate the formula (no eval!)
                    result = SafeFormulaEvaluator.evaluate(formula, eval_context)
                    derived[field_name] = result
                    if self.DEBUG:
                        print(f"    Computed {field_name}: {result:.4f}")

                except Exception as e:
                    if self.DEBUG:
                        print(f"    Warning: Could not compute {field_name}: {e}")
                    derived[field_name] = None
            else:
                # Not all required fields present
                derived[field_name] = None

        return derived

    def _clean_error_fields(self, sample: Dict) -> Dict:
        """Clean up error fields that might have symbols"""
        cleaned = {}
        error_fields = ["Zr_error"]

        for field in error_fields:
            if field in sample and sample[field] is not None:
                try:
                    raw = str(sample[field])
                    raw = raw.replace("±", "").replace("%", "").replace("ppm", "").strip()
                    cleaned[field] = float(raw)
                    if self.DEBUG:
                        print(f"    Cleaned {field}: {cleaned[field]}")
                except:
                    cleaned[field] = None

        return cleaned

    def _rule_field_value(self, rule, sample_norm, cleaned_errors, derived):
        """Return (value, found) for the field referenced by rule."""
        field = rule.get('field', '')

        if str(rule.get('operator', '')).startswith('text_'):
            # Text comparison (e.g. recorded fracture state 'fresh'/'dry'): case and
            # surrounding spaces are ignored; an empty cell counts as missing.
            raw = sample_norm.get(field)
            if raw is None or str(raw).strip() == '' or str(raw).strip().lower() == 'nan':
                return None, False
            return str(raw).strip().lower(), True

        def _num(v):
            """Text cells: '' / non-numeric text = missing, numeric text = number."""
            if isinstance(v, str):
                t = v.strip()
                if not t:
                    return None, False
                try:
                    return float(t), True
                except ValueError:
                    return None, False
            return v, True

        if field in sample_norm:
            val, ok = _num(sample_norm[field])
            if ok:
                return val, True
            return None, False
        if field in cleaned_errors:
            val, ok = _num(cleaned_errors[field])
            if ok:
                return val, True
            return None, False
        if field in derived:
            return derived[field], True
        
        # Try evaluating as a formula (e.g., "Zr_ppm/Y_ppm", "Na2O_wt+K2O_wt",
        # "Al2O3_wt/(CaO_wt+Na2O_wt+K2O_wt)") when the field name contains
        # operators that can't be a literal variable name.
        if field and any(op in field for op in '+-*/()'):
            try:
                # Build eval context from available numeric values
                eval_context = {}
                for k, v in sample_norm.items():
                    try:
                        eval_context[k] = float(v)
                    except (ValueError, TypeError):
                        pass
                for k, v in derived.items():
                    if v is not None:
                        try:
                            eval_context[k] = float(v)
                        except (ValueError, TypeError):
                            pass
                result = SafeFormulaEvaluator.evaluate(field, eval_context)
                return result, True
            except Exception:
                pass
        
        return None, False

    # ------------------------------------------------------------------
    # Explanations: what the engine saw and decided, rule by rule
    # ------------------------------------------------------------------
    _KNOWN_OPERATORS = {'>', '<', '>=', '<=', '==', 'between', 'not_between',
                        'text_equals', 'text_in', 'text_not_equals',
                        'text_contains', 'text_not_contains'}

    @staticmethod
    def _fmt(v):
        if v is None:
            return None
        if isinstance(v, float):
            return f"{v:.4f}".rstrip('0').rstrip('.')
        return str(v)

    def _expected_text(self, rule):
        op = rule.get('operator', '')
        if op == 'between' or op == 'not_between':
            if 'min' in rule and 'max' in rule:
                lo, hi = rule['min'], rule['max']
            else:
                v = rule.get('value')
                lo, hi = (v[0], v[1]) if isinstance(v, (list, tuple)) and len(v) == 2 else ('?', '?')
            word = 'between' if op == 'between' else 'NOT between'
            return f"{word} {self._fmt(lo)} and {self._fmt(hi)}"
        if op.startswith('text_'):
            wanted = rule.get('values', rule.get('value'))
            if not isinstance(wanted, (list, tuple)):
                wanted = [wanted]
            listed = ', '.join(f"'{w}'" for w in wanted if w is not None)
            word = {'text_equals': 'is', 'text_in': 'is one of', 'text_not_equals': 'is not one of',
                    'text_contains': 'contains any of', 'text_not_contains': 'contains none of'}.get(op, op)
            return f"{word} {listed}"
        v = rule.get('value')
        return f"{op} {self._fmt(v) if not isinstance(v, str) else v}"

    def explain_sample(self, sample: Dict, scheme_id: str) -> Dict[str, Any]:
        """
        Re-run a scheme on one sample and report every rule of every class, using the same
        field reading and rule checks as classify_sample. Returns a dict:
          scheme_name, description, reference, author, result, confidence, classes=[
            {name, logic, description, confidence, matched, is_result,
             rules=[{field, operator, expected, actual, found, passed, note}]}]
        """
        if scheme_id not in self.schemes:
            return {}
        sample_norm = self._normalize_sample(sample) or {}
        cleaned_errors = self._clean_error_fields(sample_norm)
        derived = self._compute_derived_fields(sample_norm)
        scheme = self.schemes[scheme_id]
        result_name, result_conf, _c, _d = self.classify_sample(sample, scheme_id)

        classes = []
        for cl in (scheme.get('classifications') or scheme.get('rules') or []):
            logic = cl.get('logic', 'AND')
            rules_out = []
            for rule in cl.get('rules', []):
                op = rule.get('operator', '')
                val, found = self._rule_field_value(rule, sample_norm, cleaned_errors, derived)
                note = ''
                passed = None
                shown_rule = rule
                if op not in self._KNOWN_OPERATORS:
                    note = (f"operator '{op}' is not supported by the classification engine, "
                            f"so this rule can never pass")
                    passed = False
                elif found:
                    resolved = self._resolve_rule_value(rule, sample_norm, derived)
                    if resolved is None:
                        note = "the threshold formula could not be computed for this sample"
                        passed = False
                    else:
                        shown_rule = resolved
                        passed = bool(self.evaluate_rule_with_value(val, resolved))
                else:
                    note = "field is empty or missing for this sample"
                    passed = False
                raw = sample_norm.get(rule.get('field', ''))
                actual = self._fmt(val) if found else None
                if found and op.startswith('text_') and raw is not None:
                    actual = str(raw).strip()          # show the cell as recorded, not lower-cased
                rules_out.append({
                    'field': rule.get('field', ''),
                    'operator': op,
                    'expected': self._expected_text(shown_rule),
                    'actual': actual,
                    'found': bool(found),
                    'passed': passed,
                    'note': note,
                })
            if logic == 'DEFAULT' and not rules_out:
                matched = True
            elif logic == 'OR':
                matched = any(r['passed'] for r in rules_out)
            else:
                matched = bool(rules_out) and all(r['passed'] for r in rules_out)
            classes.append({
                'name': cl.get('name', ''),
                'logic': logic,
                'description': cl.get('description', ''),
                'confidence': cl.get('confidence_score'),
                'priority': cl.get('priority'),
                'matched': matched,
                'rules': rules_out,
            })
        # the class the engine returned is the first one that matched
        for c in classes:
            c['is_result'] = (c['name'] == result_name and c['matched'])
        return {
            'scheme_name': scheme.get('scheme_name', scheme_id),
            'description': scheme.get('description', ''),
            'reference': scheme.get('reference', ''),
            'author': scheme.get('author', ''),
            'version': scheme.get('version', ''),
            'date_created': scheme.get('date_created', ''),
            'requires_fields': scheme.get('requires_fields', []),
            'result': result_name,
            'confidence': result_conf,
            'classes': classes,
        }

    def find_scheme_id(self, scheme_name: str):
        """scheme id for a displayed scheme name (None if unknown)."""
        for sid, sch in self.schemes.items():
            if sch.get('scheme_name') == scheme_name:
                return sid
        return None

    @staticmethod
    def _has_fallback(classifications) -> bool:
        return any(c.get('logic') == 'DEFAULT' and not c.get('rules') for c in classifications)

    def _sees_any_field(self, classifications, sample_norm, cleaned_errors, derived) -> bool:
        """True when at least one field named by a rule has a usable value for this sample."""
        for cl in classifications:
            for rule in cl.get('rules', []):
                val, found = self._rule_field_value(rule, sample_norm, cleaned_errors, derived)
                if found and val is not None:
                    return True
        return False

    @staticmethod
    def is_classified_label(label) -> bool:
        """False for status texts (INSUFFICIENT ..., NO DATA, UNCLASSIFIED, ...), true for a real class."""
        t = str(label or '').strip().upper().replace('_', ' ')
        if t in ('', 'UNCLASSIFIED', 'INVALID SAMPLE', 'SCHEME NOT FOUND'):
            return False
        return not t.startswith(('INSUFFICIENT', 'NO ', 'NOT ', 'UNKNOWN', 'INVALID', 'ERROR',
                                 'N/A', 'NA ', 'NONE', 'MISSING', 'DATA INCOMPLETE'))

    def classify_sample(self, sample: Dict, scheme_id: str) -> Tuple[str, float, str, Dict]:
        """
        Classify a single sample.
        Returns (classification_name, confidence, color, derived_fields)
        Does NOT modify the input sample.
        """
        self._log(f"\n{'='*60}\n>>> CLASSIFY_SAMPLE: {scheme_id} | Sample: {sample.get('Sample_ID', 'Unknown')}\n{'='*60}")

        if scheme_id not in self.schemes:
            self._log(f">>> ERROR: Scheme '{scheme_id}' not found")
            return ("SCHEME_NOT_FOUND", 0.0, "#808080", {})

        sample_norm = self._normalize_sample(sample)
        if sample_norm is None:
            self._log(">>> ERROR: Invalid sample after normalization")
            return ("INVALID_SAMPLE", 0.0, "#808080", {})

        cleaned_errors = self._clean_error_fields(sample_norm)
        derived = self._compute_derived_fields(sample_norm)

        scheme = self.schemes[scheme_id]
        self._log(f"\n>>> SCHEME: {scheme.get('scheme_name')}")

        classifications = scheme.get("classifications") or scheme.get("rules") or []
        self._log(f">>> Found {len(classifications)} classifications in scheme")

        # A scheme with a fallback (DEFAULT) class would label every row with that fallback,
        # even a row that holds none of the fields the scheme reads. Say so instead.
        if self._has_fallback(classifications) and not self._sees_any_field(
                classifications, sample_norm, cleaned_errors, derived):
            self._log(">>> No field of this scheme has a value: INSUFFICIENT DATA")
            return ("INSUFFICIENT DATA", 0.0, "#A9A9A9", derived)

        for i, classification in enumerate(classifications):
            name = classification.get("name", "UNNAMED")
            rules = classification.get('rules', [])
            logic = classification.get('logic', 'AND')

            self._log(f"\n>>> Testing classification #{i+1}: {name} | Logic: {logic} | Rules: {len(rules)}")

            # DEFAULT classification (fallback)
            if logic == 'DEFAULT' and not rules:
                self._log(f"    ✓ DEFAULT FALLBACK: {name}")
                confidence = classification.get("confidence_score", 0.0)
                color = classification.get("color", "#A9A9A9")
                return (name, confidence, color, derived)

            def _get_field_value(rule):
                return self._rule_field_value(rule, sample_norm, cleaned_errors, derived)

            if logic == 'OR':
                # Pass if ANY rule matches
                any_passed = False
                for j, rule in enumerate(rules):
                    val, found = _get_field_value(rule)
                    if not found:
                        self._log(f"      Rule {j+1}: {rule.get('field','')} = [MISSING]")
                        continue
                    self._log(f"      Rule {j+1}: {rule.get('field','')} = {val}")
                    rule = self._resolve_rule_value(rule, sample_norm, derived)
                    if rule is not None and self.evaluate_rule_with_value(val, rule):
                        self._log(f"        ✓ PASSED (OR — stopping early)")
                        any_passed = True
                        break
                    else:
                        self._log(f"        ✗ FAILED")
                if any_passed:
                    self._log(f"    ✓ OR MATCHED! Classification: {name}")
                    confidence = classification.get("confidence_score", 0.0)
                    color = classification.get("color", "#A9A9A9")
                    return (name, confidence, color, derived)

            else:  # AND (default)
                # Pass only if ALL rules match
                all_rules_passed = True
                for j, rule in enumerate(rules):
                    val, found = _get_field_value(rule)
                    if not found:
                        self._log(f"      Rule {j+1}: {rule.get('field','')} = [MISSING]")
                        all_rules_passed = False
                        continue
                    self._log(f"      Rule {j+1}: {rule.get('field','')} = {val}")
                    rule = self._resolve_rule_value(rule, sample_norm, derived)
                    if rule is not None and self.evaluate_rule_with_value(val, rule):
                        self._log(f"        ✓ PASSED")
                    else:
                        self._log(f"        ✗ FAILED")
                        all_rules_passed = False
                if all_rules_passed:
                    self._log(f"    ✓ ALL RULES PASSED! Classification: {name}")
                    confidence = classification.get("confidence_score", 0.0)
                    color = classification.get("color", "#A9A9A9")
                    return (name, confidence, color, derived)

        self._log("\n>>> No matching classification found")
        return ("UNCLASSIFIED", 0.0, "#A9A9A9", derived)

    _CASE_RE = re.compile(r'\s*case\s+(.*?)\s+else\s+(.*?)\s+end\s*$', re.I | re.S)
    _COND_RE = re.compile(r'^(.+?)(<=|>=|==|!=|<|>)(.+)$')

    @classmethod
    def _eval_case_when(cls, expr, variables):
        """Evaluate 'case when COND then EXPR [when ...] else EXPR end' safely (no eval)."""
        m = cls._CASE_RE.match(expr)
        if not m:
            raise ValueError("not a case expression")
        body, else_expr = m.groups()
        for branch in re.split(r'\bwhen\b', body, flags=re.I)[1:]:
            parts = re.split(r'\bthen\b', branch, maxsplit=1, flags=re.I)
            if len(parts) != 2:
                raise ValueError("bad case branch")
            cond, then_expr = parts
            c = cls._COND_RE.match(cond.strip())
            if not c:
                raise ValueError("bad condition")
            left = SafeFormulaEvaluator.evaluate(c.group(1), variables)
            right = SafeFormulaEvaluator.evaluate(c.group(3), variables)
            ok = {'<=': left <= right, '>=': left >= right, '<': left < right,
                  '>': left > right, '==': left == right, '!=': left != right}[c.group(2)]
            if ok:
                return SafeFormulaEvaluator.evaluate(then_expr, variables)
        return SafeFormulaEvaluator.evaluate(else_expr, variables)

    def _resolve_rule_value(self, rule, sample_norm, derived):
        """
        A rule's 'value' may be a formula over other fields, e.g. the alkaline /
        subalkaline divide 'case when SiO2_wt <= 45 then 5.0 ... end'.
        Returns a copy of the rule with a numeric value, or None if it cannot be
        computed for this sample (missing inputs).
        """
        if str(rule.get('operator', '')).startswith('text_'):
            return rule
        v = rule.get('value')
        if not isinstance(v, str):
            return rule
        try:
            float(v)
            return rule
        except ValueError:
            pass
        ctx = {}
        for k, val in list(sample_norm.items()) + list((derived or {}).items()):
            try:
                if val is not None and str(val).strip() != '':
                    ctx[k] = float(val)
            except (ValueError, TypeError):
                pass
        try:
            if v.strip().lower().startswith('case'):
                num = self._eval_case_when(v, ctx)
            else:
                num = SafeFormulaEvaluator.evaluate(v, ctx)
        except Exception:
            return None
        new = dict(rule)
        new['value'] = num
        return new

    def evaluate_rule_with_value(self, sample_value: float, rule: Dict) -> bool:
        """Evaluate a rule using a pre‑extracted value."""
        if sample_value is None:
            return False

        operator = rule.get('operator', '')

        if operator.startswith('text_'):
            # text_equals: value is one string; text_in: 'values' is a list; text_not_equals
            wanted = rule.get('values', rule.get('value'))
            if not isinstance(wanted, (list, tuple)):
                wanted = [wanted]
            wanted = {' '.join(str(w).split()).lower() for w in wanted if w is not None}
            have = ' '.join(str(sample_value).split()).lower()
            if operator in ('text_equals', 'text_in'):
                return have in wanted
            if operator == 'text_contains':
                return any(w and w in have for w in wanted)
            if operator == 'text_not_contains':
                return not any(w and w in have for w in wanted)
            if operator == 'text_not_equals':
                return have not in wanted
            print(f"      Unknown operator: {operator}")
            return False

        try:
            if operator == '>':
                value = float(rule.get('value', 0))
                return sample_value > value
            elif operator == '<':
                value = float(rule.get('value', 0))
                return sample_value < value
            elif operator == '>=':
                value = float(rule.get('value', 0))
                return sample_value >= value
            elif operator == '<=':
                value = float(rule.get('value', 0))
                return sample_value <= value
            elif operator == '==':
                value = float(rule.get('value', 0))
                return abs(sample_value - value) < 0.0001
            elif operator == 'between':
                if 'min' in rule and 'max' in rule:
                    min_val = float(rule['min'])
                    max_val = float(rule['max'])
                elif isinstance(rule.get('value'), list):
                    min_val, max_val = map(float, rule['value'])
                else:
                    return False
                return min_val <= sample_value <= max_val
            elif operator == 'not_between':
                if 'min' in rule and 'max' in rule:
                    min_val = float(rule['min'])
                    max_val = float(rule['max'])
                elif isinstance(rule.get('value'), list):
                    min_val, max_val = map(float, rule['value'])
                else:
                    return False
                return not (min_val <= sample_value <= max_val)
            else:
                print(f"      Unknown operator: {operator}")
                return False
        except (ValueError, TypeError) as e:
            print(f"      Error evaluating rule: {e}")
            return False

    def classify_all_samples(self, samples: Any, scheme_id: str) -> List[Dict]:
        """
        Classify all samples using ONLY the selected scheme.
        Returns a list of result dictionaries (one per sample) with keys:
            'classification', 'confidence', 'color', 'derived_fields', 'flag_for_review'
        Does NOT modify input samples.
        """
        if scheme_id not in self.schemes:
            print(f"⚠️ Classification scheme not found: {scheme_id}")
            return [{'classification': 'SCHEME_NOT_FOUND', 'confidence': 0.0,
                     'color': '#808080', 'derived_fields': {}, 'flag_for_review': False} for _ in samples]

        scheme = self.schemes[scheme_id]

        # Convert DataFrame → list of dicts
        if _pd is not None and isinstance(samples, _pd.DataFrame):
            samples = samples.to_dict(orient='records')

        if not isinstance(samples, list):
            print("⚠️ 'samples' must be a list of dicts or a pandas DataFrame")
            return []

        results = []
        classified_count = 0

        for i, sample in enumerate(samples):
            classification, confidence, color, derived = self.classify_sample(sample, scheme_id)

            # Build result entry
            result = {
                'classification': classification,
                'confidence': confidence,
                'color': color,
                'derived_fields': derived
            }

            # Add flag for review based on confidence threshold
            flag_uncertain = scheme.get('flag_uncertain', False)
            uncertain_threshold = scheme.get('uncertain_threshold', 0.7)
            if flag_uncertain:
                result['flag_for_review'] = (confidence < uncertain_threshold)
            else:
                result['flag_for_review'] = False

            results.append(result)

            if self.is_classified_label(classification):
                classified_count += 1

        print(f"✅ Classified {classified_count}/{len(samples)} samples using '{scheme['scheme_name']}'")

        return results

    def get_scheme_info(self, scheme_id: str) -> Dict[str, Any]:
        """Get detailed information about a classification scheme"""
        if scheme_id not in self.schemes:
            return {}

        scheme = self.schemes[scheme_id]

        # Count classifications
        num_classifications = len(scheme.get('classifications', []))

        # Get field requirements
        required_fields = scheme.get('requires_fields', [])

        return {
            'id': scheme_id,
            'name': scheme['scheme_name'],
            'version': scheme.get('version', '1.0'),
            'author': scheme.get('author', 'Unknown'),
            'description': scheme.get('description', ''),
            'icon': scheme.get('icon', '📊'),
            'num_classifications': num_classifications,
            'required_fields': required_fields,
            'output_column': scheme.get('output_column_name', 'Classification'),
            'classifications': [c['name'] for c in scheme.get('classifications', []) if isinstance(c, dict)]
        }


# TEST CODE (if run directly)
if __name__ == '__main__':
    print("=" * 60)
    print("CLASSIFICATION ENGINE TEST")
    print("=" * 60)

    # Initialize engine
    engine = ClassificationEngine()

    # Show available schemes
    print("\n📋 Available Schemes:")
    for scheme in engine.get_available_schemes():
        print(f"   {scheme['icon']} {scheme['name']} (v{scheme['version']})")
        print(f"      {scheme['description']}")

    # Test sample
    test_sample = {
        'Sample_ID': 'TEST_001',
        'Zr_ppm': 165,
        'Nb_ppm': 18,
        'Ti_ppm': 9500,
        'Ba_ppm': 260,
        'Rb_ppm': 15,
        'Cr_ppm': 1800,
        'Ni_ppm': 1400,
        'Wall_Thickness_mm': 3.5
    }

    # Test classification with regional_triage
    print("\n🧪 Testing with sample:", test_sample['Sample_ID'])
    print(f"   Zr: {test_sample['Zr_ppm']}, Nb: {test_sample['Nb_ppm']}")
    print(f"   Zr/Nb ratio: {test_sample['Zr_ppm'] / test_sample['Nb_ppm']:.2f}")

    if 'regional_triage' in engine.schemes:
        classification, confidence, color, derived = engine.classify_sample(test_sample, 'regional_triage')
        print(f"\n🎯 Classification: {classification}")
        print(f"   Confidence: {confidence:.0%}")
        print(f"   Color: {color}")
        print(f"   Derived: {derived}")

    print("\n" + "=" * 60)
