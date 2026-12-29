"""Retrieve existing human-authored pipelines; never synthesize recipe stages."""

from _data_kind import kind_keywords as _kind_keywords
import json, math
from collections import Counter
from importlib.resources import files
from .opsearch import detect_lang, normalize_data_kind, tokenize

def load_recipe_index():
    data=json.loads((files("fullseye")/"data"/"RECIPE_INDEX.json").read_text(encoding="utf-8"))
    if not data.get("recipes"): raise ValueError("RECIPE_INDEX.json is empty")
    return data

@_kind_keywords(in_sort="in_kind", out_sort="out_kind")
def find_recipes(query,*,limit=2,in_kind=None,out_kind=None,lang=None,runner=None,index=None):
    """BM25 over hand-written recipes. *runner* = "mcp" keeps only recipes MCP fullseye_pipeline can run as is.
    *index* = an already-loaded RECIPE_INDEX dict (the retrieval report measures an older index with it)."""
    recipes=(index or load_recipe_index())["recipes"]; lang=lang or detect_lang(query); q=set(tokenize(query))
    in_kind, out_kind = normalize_data_kind(in_kind), normalize_data_kind(out_kind)
    docs=[Counter(tokenize(r["index_text"].get(lang) or r["index_text"]["en"])) for r in recipes]
    df=Counter(t for doc in docs for t in doc); ranked=[]
    for recipe,doc in zip(recipes,docs):
        recipe_in, recipe_out = normalize_data_kind(recipe["input_sort"]), normalize_data_kind(recipe["output_sort"])
        if in_kind and recipe_in!=in_kind: continue
        if out_kind and recipe_out!=out_kind: continue
        if runner and recipe.get("runner","mcp")!=runner: continue
        score=sum((1+math.log(doc[t]))*math.log((len(docs)+1)/(df[t]+.5)) for t in q if doc[t])
        if score:
            public={k:v for k,v in recipe.items() if k!="index_text"}
            public["input_sort"], public["output_sort"] = recipe_in, recipe_out
            public["score"]=round(score,3); ranked.append((-score,recipe["name"],public))
    ranked.sort(); return [r for _,_,r in ranked[:limit]]
