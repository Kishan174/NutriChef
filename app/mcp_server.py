# ruff: noqa
import json
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("NutriChef MCP Server")

# Mock database of ingredient nutrition per 100g
NUTRITION_DB = {
    "chicken breast": {"calories": 165, "protein": 31, "carbs": 0, "fat": 3.6},
    "salmon": {"calories": 208, "protein": 20, "carbs": 0, "fat": 13},
    "tofu": {"calories": 76, "protein": 8, "carbs": 1.9, "fat": 4.8},
    "egg": {"calories": 155, "protein": 13, "carbs": 1.1, "fat": 11},
    "quinoa": {"calories": 120, "protein": 4.4, "carbs": 21, "fat": 1.9},
    "brown rice": {"calories": 111, "protein": 2.6, "carbs": 23, "fat": 0.9},
    "sweet potato": {"calories": 86, "protein": 1.6, "carbs": 20, "fat": 0.1},
    "broccoli": {"calories": 34, "protein": 2.8, "carbs": 7, "fat": 0.4},
    "spinach": {"calories": 23, "protein": 2.9, "carbs": 3.6, "fat": 0.4},
    "avocado": {"calories": 160, "protein": 2, "carbs": 9, "fat": 15},
    "almonds": {"calories": 579, "protein": 21, "carbs": 22, "fat": 49},
    "peanut butter": {"calories": 588, "protein": 25, "carbs": 20, "fat": 50},
}

# Mock database of ingredient substitutes
SUBSTITUTES_DB = {
    "peanut butter": {"substitute": "sunflower seed butter", "reason": "nut-free option"},
    "chicken breast": {"substitute": "tofu or tempeh", "reason": "vegetarian/vegan protein alternative"},
    "salmon": {"substitute": "chickpeas (for texture) or algal oil (for omega-3)", "reason": "vegan alternative"},
    "egg": {"substitute": "chia seeds or flaxseeds mixed with water", "reason": "egg-free binder alternative"},
    "almonds": {"substitute": "pumpkin seeds or sunflower seeds", "reason": "tree nut allergy alternative"},
    "cow milk": {"substitute": "almond milk or oat milk", "reason": "dairy-free/lactose-free alternative"},
    "soy sauce": {"substitute": "coconut aminos", "reason": "soy-free/gluten-free alternative"},
}

@mcp.tool()
def get_nutritional_info(ingredient: str) -> str:
    """Gets the nutritional info (calories, protein, carbs, fat per 100g) for a given ingredient.

    Args:
        ingredient: The name of the ingredient (e.g. 'salmon', 'tofu').

    Returns:
        A JSON string containing the nutritional details or a missing message.
    """
    name = ingredient.strip().lower()
    for db_key, values in NUTRITION_DB.items():
        if db_key in name or name in db_key:
            return json.dumps({"ingredient": db_key, "nutrition_per_100g": values})
    
    return json.dumps({
        "ingredient": ingredient, 
        "nutrition_per_100g": {"calories": 100, "protein": 5, "carbs": 15, "fat": 2},
        "note": "Ingredient not in database. Showing average default values."
    })

@mcp.tool()
def search_recipes(dietary_restriction: str, main_ingredient: str) -> str:
    """Searches for healthy recipes matching a dietary restriction and a main ingredient.

    Args:
        dietary_restriction: The dietary restriction (e.g. 'vegan', 'keto', 'gluten-free').
        main_ingredient: The key ingredient to build the meal around (e.g. 'tofu', 'salmon').

    Returns:
        A markdown-formatted summary of matching recipes.
    """
    diet = dietary_restriction.strip().lower()
    ing = main_ingredient.strip().lower()
    
    recipes = [
        {
            "name": f"Crispy Lemon Herb {main_ingredient.title()}",
            "diet": ["gluten-free", "low-carb", "keto"],
            "ingredients": [main_ingredient, "olive oil", "lemon juice", "rosemary", "garlic"],
            "calories": 350
        },
        {
            "name": f"Spiced {main_ingredient.title()} with Quinoa Bowl",
            "diet": ["high-protein", "gluten-free"],
            "ingredients": [main_ingredient, "quinoa", "spinach", "cherry tomatoes", "avocado"],
            "calories": 480
        },
        {
            "name": f"Sesame Ginger {main_ingredient.title()} Stir-fry",
            "diet": ["vegan", "vegetarian", "dairy-free"],
            "ingredients": [main_ingredient, "broccoli", "bell peppers", "soy sauce", "ginger", "sesame oil"],
            "calories": 290
        }
    ]
    
    # Filter matching recipes
    matches = []
    for r in recipes:
        # Check if dietary restriction matches or if it fits the ingredient profile
        is_diet_match = diet in r["diet"] or (diet == "vegan" and "tofu" in ing) or (diet == "vegetarian" and "tofu" in ing)
        if is_diet_match:
            matches.append(r)
            
    if not matches:
        # Return a fallback recipe
        fallback = {
            "name": f"Universal Healthy {main_ingredient.title()} Plate",
            "diet": [dietary_restriction],
            "ingredients": [main_ingredient, "olive oil", "mixed steamed vegetables"],
            "calories": 320
        }
        matches.append(fallback)
        
    result = "### Matching Recipes Found:\n\n"
    for r in matches:
        result += f"- **{r['name']}** ({r['calories']} kcal)\n"
        result += f"  - *Diets*: {', '.join(r['diet'])}\n"
        result += f"  - *Ingredients*: {', '.join(r['ingredients'])}\n\n"
        
    return result

@mcp.tool()
def get_ingredient_substitute(ingredient: str) -> str:
    """Finds a healthy or allergy-safe substitute for a given ingredient.

    Args:
        ingredient: The ingredient to replace (e.g. 'peanut butter', 'cow milk').

    Returns:
        A JSON string containing the recommended substitute and the reason.
    """
    name = ingredient.strip().lower()
    for db_key, values in SUBSTITUTES_DB.items():
        if db_key in name or name in db_key:
            return json.dumps({"original": db_key, "substitute": values["substitute"], "reason": values["reason"]})
            
    return json.dumps({
        "original": ingredient,
        "substitute": f"organic {ingredient}",
        "reason": "No direct substitution found. Recommended choosing organic/whole-food variant."
    })

@mcp.tool()
def estimate_grocery_cost(items_json: str) -> str:
    """Estimates the local supermarket cost breakdown for list of items.

    Args:
        items_json: A JSON list of items to price (e.g. '[\"salmon\", \"broccoli\"]')

    Returns:
        A JSON string containing itemized mock pricing and total cost.
    """
    try:
        items = json.loads(items_json)
    except Exception:
        # If it's a comma-separated string instead of JSON list
        items = [i.strip() for i in items_json.split(",")]
        
    prices = {
        "chicken breast": 7.99,
        "salmon": 12.99,
        "tofu": 2.49,
        "egg": 3.99,
        "quinoa": 4.29,
        "brown rice": 1.99,
        "sweet potato": 1.49,
        "broccoli": 2.29,
        "spinach": 2.99,
        "avocado": 1.50,
        "almonds": 6.99,
        "peanut butter": 3.49,
    }
    
    breakdown = {}
    total = 0.0
    for item in items:
        item_lower = item.lower()
        matched_price = 2.99 # fallback default price
        matched_name = item
        for name, price in prices.items():
            if name in item_lower or item_lower in name:
                matched_price = price
                matched_name = name
                break
        breakdown[matched_name] = f"${matched_price:.2f}"
        total += matched_price
        
    return json.dumps({
        "itemized_prices": breakdown,
        "estimated_total_usd": f"${total:.2f}",
        "note": "Prices are simulated averages based on regional market pricing."
    })

if __name__ == "__main__":
    mcp.run()
