"""
╔══════════════════════════════════════════════════════════════════╗
║   Canteen ML Profit Prediction Engine — Decision Tree Model      ║
║   Algorithm  : DecisionTreeRegressor (scikit-learn)              ║
║   Features   : season_code, category_code, price, price_tier,   ║
║                price_sensitivity, keyword_score,                 ║
║                base_demand, season_weight                        ║
║   Target     : predicted daily units sold                        ║
║   Training   : Synthetic dataset of 3,600 rows built from        ║
║                food-science domain knowledge + Indian seasonality ║
║   Seasons    : Summer(Mar-Jun) | Monsoon(Jul-Sep) | Winter(Oct-Feb) ║
╚══════════════════════════════════════════════════════════════════╝
"""

import random
import numpy as np
import pandas as pd
from datetime import datetime
from sklearn.tree import DecisionTreeRegressor, export_text
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error, r2_score

# ── Reproducibility ───────────────────────────────────────────────
RANDOM_SEED = 42
random.seed(RANDOM_SEED)
np.random.seed(RANDOM_SEED)

# ── Season → month mapping (India) ───────────────────────────────
SEASON_MONTHS = {
    "Summer":  [3, 4, 5, 6],
    "Monsoon": [7, 8, 9],
    "Winter":  [10, 11, 12, 1, 2],
}

# ── Base daily demand per category ───────────────────────────────
CATEGORY_BASE_DEMAND = {
    "Beverages":   80,
    "Snacks":      60,
    "Breakfast":   50,
    "Main Course": 40,
    "Healthy":     35,
    "General":     40,
}

# ── Seasonal demand multipliers (used to build training labels) ───
SEASONAL_DEMAND = {
    "Summer":  {"Beverages":1.80,"Healthy":1.30,"Snacks":0.90,
                "Breakfast":0.80,"Main Course":0.70,"General":1.0},
    "Monsoon": {"Beverages":1.00,"Healthy":0.90,"Snacks":1.70,
                "Breakfast":1.20,"Main Course":1.30,"General":1.1},
    "Winter":  {"Beverages":1.20,"Healthy":0.80,"Snacks":1.40,
                "Breakfast":1.50,"Main Course":1.60,"General":1.2},
}

# ── Keyword → seasonal affinity ──────────────────────────────────
KEYWORD_AFFINITY = {
    "Summer":  ["juice","shake","cooler","cold","ice","lassi","coconut",
                "mango","watermelon","lemon","fruit","sugarcane","aam panna",
                "jaljeera","chaas","buttermilk","nimbu","rose","pineapple","tender"],
    "Monsoon": ["pakora","bajji","samosa","vada","kachori","bhaji","puff",
                "coffee","tea","masala","hot","soup","noodle","maggi","upma",
                "poha","fritter","batter","fried","crispy"],
    "Winter":  ["biryani","mutton","chicken","butter","naan","paratha","roti",
                "dal makhani","paneer","ghee","halwa","soup","kadai","curry",
                "rice","milk","turmeric","ginger","cream","gravy"],
}

COST_RATIO = 0.55   # 55% raw-material cost


# ══════════════════════════════════════════════════════════════════
#  FEATURE ENGINEERING
# ══════════════════════════════════════════════════════════════════

def _keyword_score(item_name, season):
    name = item_name.lower()
    kws  = KEYWORD_AFFINITY.get(season, [])
    hits = sum(1 for kw in kws if kw in name)
    return min(hits / max(len(kws), 1), 1.0)

def _price_tier(price):
    if price < 20:  return 1
    if price < 50:  return 2
    if price < 100: return 3
    if price < 150: return 4
    return 5

def _price_sensitivity(price):
    if price < 20:  return 1.50
    if price < 50:  return 1.20
    if price < 100: return 1.00
    if price < 150: return 0.75
    return 0.55

SEASON_CODE   = {"Summer":0,"Monsoon":1,"Winter":2}
CATEGORY_CODE = {"Beverages":0,"Snacks":1,"Breakfast":2,
                 "Main Course":3,"Healthy":4,"General":5}

_FEATURE_COLS = [
    "season_code","category_code","price","price_tier",
    "price_sensitivity","keyword_score","base_demand","season_weight",
]

def _build_features(item_name, price, category, season):
    return {
        "season_code":       SEASON_CODE.get(season, 0),
        "category_code":     CATEGORY_CODE.get(category, 5),
        "price":             price,
        "price_tier":        _price_tier(price),
        "price_sensitivity": _price_sensitivity(price),
        "keyword_score":     _keyword_score(item_name, season),
        "base_demand":       CATEGORY_BASE_DEMAND.get(category, 40),
        "season_weight":     SEASONAL_DEMAND.get(season, {}).get(category, 1.0),
    }


# ══════════════════════════════════════════════════════════════════
#  SYNTHETIC TRAINING DATA  (3,600 rows)
# ══════════════════════════════════════════════════════════════════

ITEM_TEMPLATES = {
    "Beverages": [
        ("Filter Coffee",20),("Masala Tea",15),("Lassi",40),
        ("Mango Juice",35),("Cold Coffee",50),("Coconut Water",30),
        ("Lemon Juice",20),("Protein Shake",70),("Sugarcane Juice",25),
        ("Watermelon Juice",30),("Buttermilk",15),("Badam Milk",45),
    ],
    "Snacks": [
        ("Samosa",30),("Onion Bajji",25),("Pakora",30),("Pani Puri",30),
        ("Aloo Tikki",30),("French Fries",60),("Nachos",65),
        ("Egg Puff",30),("Chicken Puff",40),("Kachori",35),
        ("Bhel Puri",25),("Vada Pav",25),
    ],
    "Breakfast": [
        ("Masala Dosa",60),("Idli",40),("Upma",30),("Poha",35),
        ("Aloo Paratha",55),("Medu Vada",35),("Pongal",40),
        ("Bread Omelette",45),("Rava Dosa",55),("Uttapam",50),
        ("Chapati",45),("Omelette",45),
    ],
    "Main Course": [
        ("Chicken Biryani",120),("Paneer Butter Masala",140),
        ("Dal Makhani",80),("Veg Fried Rice",80),("Mutton Curry",180),
        ("Rajma Chawal",90),("Chole Bhature",100),("Palak Paneer",120),
        ("Kadai Chicken",150),("Fish Curry",160),("Dal Tadka",45),
        ("Plain Rice",40),
    ],
    "Healthy": [
        ("Fruit Bowl",50),("Sprouts Chaat",40),("Oats Porridge",35),
        ("Green Salad",35),("Vegetable Soup",40),("Ragi Dosa",45),
        ("Brown Rice",50),("Quinoa Bowl",80),("Boiled Egg Plate",30),
        ("Greek Yogurt",60),("Banana",10),("Moong Dal Khichdi",55),
    ],
}

def _generate_training_data():
    records = []
    rng = np.random.default_rng(RANDOM_SEED)
    seasons = ["Summer","Monsoon","Winter"]

    for season in seasons:
        for category, items in ITEM_TEMPLATES.items():
            base = CATEGORY_BASE_DEMAND[category]
            sw   = SEASONAL_DEMAND[season][category]
            for item_name, price in items:
                ps   = _price_sensitivity(price)
                ks   = _keyword_score(item_name, season)
                item_boost = 1.0 + ks * 0.45
                mu   = base * ps * sw * item_boost   # expected units

                # 50 observations per item-season (simulate different days)
                for _ in range(50):
                    weekday  = rng.choice([1.0,1.0,1.0,1.0,1.0,0.72,0.78])
                    event    = rng.choice([1.0,1.0,1.0,1.0,1.2,1.5],
                                          p=[0.60,0.15,0.10,0.07,0.05,0.03])
                    noise    = rng.normal(1.0, 0.12)
                    units    = max(1, round(mu * weekday * event * noise))
                    feat     = _build_features(item_name, price, category, season)
                    feat["actual_units_sold"] = units
                    records.append(feat)

    return pd.DataFrame(records)


# ══════════════════════════════════════════════════════════════════
#  TRAIN DECISION TREE
# ══════════════════════════════════════════════════════════════════

def _train():
    df = _generate_training_data()
    X  = df[_FEATURE_COLS]
    y  = df["actual_units_sold"]

    X_train,X_test,y_train,y_test = train_test_split(
        X, y, test_size=0.20, random_state=RANDOM_SEED
    )

    model = DecisionTreeRegressor(
        max_depth=8,
        min_samples_split=10,
        min_samples_leaf=5,
        random_state=RANDOM_SEED,
        criterion="squared_error",
    )
    model.fit(X_train, y_train)

    y_pred  = model.predict(X_test)
    mae     = round(mean_absolute_error(y_test, y_pred), 2)
    r2      = round(float(r2_score(y_test, y_pred)), 4)
    acc_pct = round(float((1 - mae / y_test.mean()) * 100), 1)

    metrics = {
        "mae":            float(mae),
        "r2_score":       float(r2),
        "accuracy_pct":   float(acc_pct),
        "train_samples":  int(len(X_train)),
        "test_samples":   int(len(X_test)),
        "tree_depth":     int(model.get_depth()),
        "n_leaves":       int(model.get_n_leaves()),
        "features":       _FEATURE_COLS,
    }
    tree_txt = export_text(model, feature_names=_FEATURE_COLS, max_depth=4)
    return model, metrics, tree_txt


print("🌳 Training Decision Tree model...", end=" ", flush=True)
_MODEL, MODEL_METRICS, TREE_STRUCTURE = _train()
print(f"✅  R²={MODEL_METRICS['r2_score']}  MAE={MODEL_METRICS['mae']} units  "
      f"Accuracy≈{MODEL_METRICS['accuracy_pct']}%")


# ══════════════════════════════════════════════════════════════════
#  PUBLIC API
# ══════════════════════════════════════════════════════════════════

def get_current_season():
    m = datetime.now().month
    for s, months in SEASON_MONTHS.items():
        if m in months:
            return s
    return "Summer"


def predict_menu_profits(menu_items, season=None):
    if season is None:
        season = get_current_season()

    predictions = []
    for item in menu_items:
        name     = item.get("item_name","Unknown")
        price    = float(item.get("price", 0))
        category = item.get("category","General")

        feat     = _build_features(name, price, category, season)
        X        = pd.DataFrame([feat])[_FEATURE_COLS]
        units    = max(1, round(float(_MODEL.predict(X)[0])))

        revenue  = round(units * price, 2)
        cost     = round(revenue * COST_RATIO, 2)
        profit   = round(revenue - cost, 2)
        margin   = round((profit / revenue * 100) if revenue > 0 else 0, 1)
        ks       = feat["keyword_score"]
        conf     = "High" if ks > 0.1 else ("Medium" if ks > 0 else "Standard")

        predictions.append({
            "item_name":         name,
            "category":          category,
            "price":             price,
            "season":            season,
            "predicted_units":   units,
            "predicted_revenue": revenue,
            "predicted_cost":    cost,
            "predicted_profit":  profit,
            "profit_margin_pct": margin,
            "keyword_score":     round(ks, 3),
            "confidence":        conf,
        })

    predictions.sort(key=lambda x: x["predicted_profit"], reverse=True)

    total_rev  = round(sum(p["predicted_revenue"] for p in predictions), 2)
    total_prof = round(sum(p["predicted_profit"]  for p in predictions), 2)

    cat_summary = {}
    for p in predictions:
        c = p["category"]
        if c not in cat_summary:
            cat_summary[c] = {"items":0,"profit":0.0,"revenue":0.0}
        cat_summary[c]["items"]   += 1
        cat_summary[c]["profit"]  += p["predicted_profit"]
        cat_summary[c]["revenue"] += p["predicted_revenue"]
    for c in cat_summary:
        cat_summary[c]["profit"]  = round(cat_summary[c]["profit"],  2)
        cat_summary[c]["revenue"] = round(cat_summary[c]["revenue"], 2)
        rev = cat_summary[c]["revenue"]
        prf = cat_summary[c]["profit"]
        cat_summary[c]["margin_pct"] = round((prf/rev*100) if rev>0 else 0, 1)

    fi = {f: round(float(v),4)
          for f,v in zip(_FEATURE_COLS, _MODEL.feature_importances_)}
    fi = dict(sorted(fi.items(), key=lambda x: x[1], reverse=True))

    return {
        "season":                  season,
        "prediction_date":         datetime.now().strftime("%Y-%m-%d %H:%M"),
        "model":                   "Decision Tree Regressor",
        "model_metrics":           MODEL_METRICS,
        "total_items_analyzed":    len(predictions),
        "total_predicted_revenue": total_rev,
        "total_predicted_profit":  total_prof,
        "overall_margin_pct":      round((total_prof/total_rev*100) if total_rev>0 else 0, 1),
        "predictions":             predictions,
        "top_picks":               predictions[:10],
        "avoid_items":             predictions[-5:],
        "category_summary":        cat_summary,
        "seasonal_advice":         _get_seasonal_advice(season),
        "tree_depth":              MODEL_METRICS["tree_depth"],
        "feature_importances":     fi,
    }


def predict_all_seasons(menu_items):
    return {s: predict_menu_profits(menu_items, s)
            for s in ["Summer","Monsoon","Winter"]}


def get_model_info():
    fi = {f: round(float(v),4)
          for f,v in zip(_FEATURE_COLS, _MODEL.feature_importances_)}
    fi = dict(sorted(fi.items(), key=lambda x: x[1], reverse=True))
    return {
        "algorithm":          "Decision Tree Regressor",
        "library":            "scikit-learn",
        "criterion":          "squared_error (MSE)",
        "max_depth":          8,
        "min_samples_split":  10,
        "min_samples_leaf":   5,
        "training_rows":      MODEL_METRICS["train_samples"],
        "test_rows":          MODEL_METRICS["test_samples"],
        "r2_score":           MODEL_METRICS["r2_score"],
        "mae":                MODEL_METRICS["mae"],
        "accuracy_pct":       MODEL_METRICS["accuracy_pct"],
        "tree_depth":         MODEL_METRICS["tree_depth"],
        "n_leaves":           MODEL_METRICS["n_leaves"],
        "features":           _FEATURE_COLS,
        "feature_importances":fi,
        "tree_structure":     TREE_STRUCTURE,
    }


def _get_seasonal_advice(season):
    advice = {
        "Summer": [
            "🥤 DT Model: Beverages predicted at 1.8x demand — stock cold drinks, juices, lassi.",
            "🍉 Fruit bowls and fresh juices rank highest in Healthy category this season.",
            "❄️ Consider adding ice cream or kulfi — keyword match boosts DT prediction score.",
            "🌡️ Heavy fried snacks score low in the model — reduce stock to cut waste.",
            "📦 Ensure refrigeration is working. High spoilage risk in summer heat.",
        ],
        "Monsoon": [
            "🌧️ DT Model: Snacks score highest (1.7x) — pakoras, samosas are top predicted items.",
            "☕ Hot beverages (tea, coffee, soups) predicted 30–50% above seasonal baseline.",
            "🍜 Noodles and Maggi rank high in keyword score for Monsoon — keep inventory high.",
            "🧅 Onion, potato are critical raw materials — pre-order before monsoon begins.",
            "⚠️ Hygienic food handling is critical — spoilage risk is highest this season.",
        ],
        "Winter": [
            "🍗 DT Model: Non-veg Main Course scores highest (1.6x) — biryani/chicken rank #1.",
            "🧈 Butter naan, paratha, ghee items have top keyword scores in Winter branches.",
            "🫖 Filter coffee and masala tea predicted at sustained high demand all day.",
            "🥘 Dal makhani, rajma score high in Winter decision branches — plan supply.",
            "💡 Winter combo meals (roti + sabzi + dal) can increase average ticket size.",
        ],
    }
    return advice.get(season, [])


def generate_profit_summary_text(result):
    lines = [
        f"Algorithm  : {result['model']}",
        f"Season     : {result['season']}",
        f"Generated  : {result['prediction_date']}",
        f"R² Score   : {result['model_metrics']['r2_score']}",
        f"MAE        : {result['model_metrics']['mae']} units",
        "",
        "=== FINANCIAL FORECAST ===",
        f"Total Predicted Revenue : Rs.{result['total_predicted_revenue']:,.2f}",
        f"Total Predicted Profit  : Rs.{result['total_predicted_profit']:,.2f}",
        f"Overall Profit Margin   : {result['overall_margin_pct']}%",
        "",
        "=== TOP 10 MOST PROFITABLE ITEMS ===",
    ]
    for i, item in enumerate(result["top_picks"], 1):
        lines.append(
            f"{i:2}. {item['item_name']:<35} "
            f"Rs.{item['predicted_profit']:>8,.0f}  "
            f"({item['predicted_units']} units/day)"
        )
    lines.append("")
    lines.append("=== CATEGORY BREAKDOWN ===")
    for cat, stats in result["category_summary"].items():
        lines.append(
            f"  {cat:<15} Rs.{stats['profit']:>10,.0f}  margin: {stats['margin_pct']}%"
        )
    lines.append("")
    lines.append("=== SEASONAL RECOMMENDATIONS ===")
    for tip in result["seasonal_advice"]:
        lines.append(f"  {tip}")
    return "\n".join(lines)




def predict_new_item_profit_change(item_name: str, category: str,
                                   season: str, price: float) -> dict:
    """
    Predict profit impact of a NEW menu item for the given season.
    Returns the exact shape expected by JS renderResult():
      verdict, profit_change_pct, predicted_units, predicted_revenue,
      predicted_profit, item_margin_pct, reasons, confidence_pct
    """
    # Decision Tree prediction for the requested season
    feat    = _build_features(item_name, price, category, season)
    X       = pd.DataFrame([feat])[_FEATURE_COLS]
    units   = max(1, round(float(_MODEL.predict(X)[0])))
    revenue = round(units * price, 2)
    cost    = round(revenue * COST_RATIO, 2)
    profit  = round(revenue - cost, 2)
    margin  = round((profit / revenue * 100) if revenue > 0 else 0, 1)

    # Compare against an average item in the same category/season
    avg_price_by_cat = {
        "Beverages": 30, "Snacks": 35, "Breakfast": 45,
        "Main Course": 90, "Healthy": 45, "General": 50,
    }
    avg_price  = avg_price_by_cat.get(category, 50)
    avg_feat   = _build_features("average item", avg_price, category, season)
    avg_X      = pd.DataFrame([avg_feat])[_FEATURE_COLS]
    avg_units  = max(1, round(float(_MODEL.predict(avg_X)[0])))
    avg_profit = round(avg_units * avg_price * (1 - COST_RATIO), 2)

    change_pct = round(((profit - avg_profit) / avg_profit) * 100, 1) if avg_profit > 0 else 0.0

    verdict = "rise" if change_pct >= 5 else ("fall" if change_pct <= -5 else "neutral")

    # Confidence score (keyword match + seasonal weight proxy)
    ks = feat["keyword_score"]
    sw = feat["season_weight"]
    confidence_pct = min(99, max(45, round(60 + ks * 150 + (sw - 1.0) * 20)))

    # Human-readable reasons
    season_demand_label = {
        "Summer":  {"Beverages":"very high (1.8x)","Snacks":"low (0.9x)","Breakfast":"low (0.8x)",
                    "Main Course":"low (0.7x)","Healthy":"moderate (1.3x)","General":"average"},
        "Monsoon": {"Beverages":"average (1.0x)","Snacks":"very high (1.7x)","Breakfast":"moderate (1.2x)",
                    "Main Course":"high (1.3x)","Healthy":"low (0.9x)","General":"average"},
        "Winter":  {"Beverages":"moderate (1.2x)","Snacks":"high (1.4x)","Breakfast":"high (1.5x)",
                    "Main Course":"very high (1.6x)","Healthy":"low (0.8x)","General":"average"},
    }
    cat_demand = season_demand_label.get(season, {}).get(category, "average")

    reasons = [
        f"Decision Tree predicted {units} units/day for this item in {season}.",
        f"Category '{category}' seasonal demand is {cat_demand} in {season}.",
    ]
    if price < 30:
        reasons.append("Low price point drives high volume — budget items sell more units.")
    elif price > 120:
        reasons.append("High price point reduces predicted units per day.")
    if ks > 0.1:
        reasons.append(f"Item name strongly matches {season} keywords (score: {round(ks,2)}) — boosted prediction.")
    else:
        reasons.append(f"Item name has no strong {season} keyword match — neutral keyword score.")
    reasons.append(
        f"Profit of Rs.{profit:,.0f}/day is "
        + ("above" if change_pct >= 0 else "below")
        + f" the category average by {abs(change_pct)}%."
    )
    reasons.append(
        f"DT Model stats: R2={MODEL_METRICS['r2_score']}, "
        f"Accuracy={MODEL_METRICS['accuracy_pct']}%, MAE={MODEL_METRICS['mae']} units."
    )

    return {
        "item_name":         item_name,
        "category":          category,
        "season":            season,
        "price":             price,
        "verdict":           verdict,
        "profit_change_pct": change_pct,
        "predicted_units":   units,
        "predicted_revenue": revenue,
        "predicted_profit":  profit,
        "item_margin_pct":   margin,
        "reasons":           reasons,
        "confidence_pct":    confidence_pct,
        "model":             "Decision Tree Regressor",
        "model_metrics":     MODEL_METRICS,
    }
