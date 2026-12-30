"""Vector arithmetic over named columns. No Python evaluation or attribute lookup."""
import ast
import math
import operator
import numpy as np
import pandas as pd

OPS = {ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,
       ast.Gt:operator.gt,ast.GtE:operator.ge,ast.Lt:operator.lt,ast.LtE:operator.le,
       ast.Eq:operator.eq,ast.NotEq:operator.ne}


def formula(text, frame, *, signal=False):
    if not isinstance(text,str) or len(text)>512:
        raise ValueError("公式最长 512 字符")
    try:
        root = ast.parse(text,mode="eval")
    except (SyntaxError,ValueError) as error:
        raise ValueError("公式格式错误") from error
    if sum(1 for _ in ast.walk(root))>128:
        raise ValueError("公式过于复杂")

    def calc(node):
        if isinstance(node,ast.Name) and node.id in frame:
            return pd.to_numeric(frame[node.id],errors="raise").astype(float)
        if isinstance(node,ast.Constant) and type(node.value) in (float,int) and math.isfinite(node.value):
            return float(node.value)
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
            return calc(node.operand) * (-1 if isinstance(node.op,ast.USub) else 1)
        if isinstance(node,ast.BinOp) and type(node.op) in OPS:
            value = OPS[type(node.op)](calc(node.left),calc(node.right))
            if isinstance(value,pd.Series):
                return value.replace([np.inf,-np.inf],np.nan)
            if math.isfinite(value):
                return value
        if isinstance(node,ast.Compare) and len(node.ops)==1 and type(node.ops[0]) in OPS:
            left,right = calc(node.left),calc(node.comparators[0])
            return OPS[type(node.ops[0])](left,right) & pd.notna(left) & pd.notna(right)
        if isinstance(node,ast.BoolOp):
            parts = [calc(v) for v in node.values]
            if not all(pd.api.types.is_bool_dtype(v) for v in parts):
                raise ValueError("and/or 两侧须为比较条件")
            return (np.logical_and if isinstance(node.op,ast.And) else np.logical_or).reduce(parts)
        raise ValueError("仅允许数值、已知列名、四则运算、比较、and/or")

    try:
        out = pd.Series(calc(root.body),index=frame.index)
    except (ZeroDivisionError,OverflowError) as error:
        raise ValueError("公式除零或溢出") from error
    if signal and not pd.api.types.is_bool_dtype(out):
        raise ValueError("交易信号须为布尔比较条件")
    return out


def aggregate(frame, spec, groups):
    operations = {"mean":"mean","sum":lambda x:x.sum(min_count=1),"min":"min","max":"max",
                  "count":"count","distinct":"nunique","median":"median","std":"std",
                  "first":lambda x:x.iloc[0],"last":lambda x:x.iloc[-1],
                  "period_return":lambda x:(x.iloc[-1]/x.iloc[0]-1)*100 if len(x)>1 and x.iloc[0] else None,
                  "drawdown":lambda x:(x/x.cummax()-1).min()*100}
    mapping = {}
    for m in spec:
        field,op = m["field"],m["op"]
        alias = m.get("alias") or op+"_"+field
        if field not in frame or op not in operations or alias in mapping or alias in groups:
            raise ValueError("无效聚合字段、运算或重复输出名")
        if op not in ("count","distinct","first","last","min","max") and not pd.api.types.is_numeric_dtype(frame[field]):
            raise ValueError(f"{field} 不是数值列")
        mapping[alias] = (field,operations[op])
    if not mapping:
        raise ValueError("请提供 aggregate")
    if not groups and frame.empty:
        return pd.DataFrame(columns=list(mapping))
    grouped = frame.groupby(groups if groups else np.zeros(len(frame),dtype=int),dropna=False,sort=False)
    return grouped.agg(**mapping).reset_index(drop=not groups)
