"""Retrieve existing human-authored pipelines; never synthesize recipe stages."""
import json, math
from collections import Counter
from importlib.resources import files
from .opsearch import detect_lang, normalize_sort, tokenize

def load_recipe_index():
    data=json.loads((files("fullseye")/"data"/"RECIPE_INDEX.json").read_text(encoding="utf-8"))
    if not data.get("recipes"): raise ValueError("RECIPE_INDEX.json is empty")
    return data

def find_recipes(query,*,limit=2,in_sort=None,out_sort=None,lang=None,runner=None,index=None):
    """BM25 over hand-written recipes. *runner* = "mcp" keeps only recipes MCP fullseye_pipeline can run as is.
    *index* = an already-loaded RECIPE_INDEX dict (the retrieval report measures an older index with it)."""
    recipes=(index or load_recipe_index())["recipes"]; lang=lang or detect_lang(query); q=set(tokenize(query))
    in_sort, out_sort = normalize_sort(in_sort), normalize_sort(out_sort)
    docs=[Counter(tokenize(r["index_text"].get(lang) or r["index_text"]["en"])) for r in recipes]
    df=Counter(t for doc in docs for t in doc); ranked=[]
    for recipe,doc in zip(recipes,docs):
        recipe_in, recipe_out = normalize_sort(recipe["input_sort"]), normalize_sort(recipe["output_sort"])
        if in_sort and recipe_in!=in_sort: continue
        if out_sort and recipe_out!=out_sort: continue
        if runner and recipe.get("runner","mcp")!=runner: continue
        score=sum((1+math.log(doc[t]))*math.log((len(docs)+1)/(df[t]+.5)) for t in q if doc[t])
        if score:
            public={k:v for k,v in recipe.items() if k!="index_text"}
            public["input_sort"], public["output_sort"] = recipe_in, recipe_out
            public["score"]=round(score,3); ranked.append((-score,recipe["name"],public))
    ranked.sort(); return [r for _,_,r in ranked[:limit]]
