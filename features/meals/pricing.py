from decimal import Decimal, ROUND_HALF_UP

_CENT = Decimal("0.01")


def cost_for_servings(
    estimated_cost,
    cost_of_food_used,
    servings: int,
) -> Decimal:
    """
    estimated_cost is the cost to BUY the ingredients for one serving (whole
    packs). cost_of_food_used is the cost of the food actually used for one
    serving.

    More servings use up more of the packs you had to buy anyway, so the
    shopping cost does not grow in step with the servings. It is estimated
    as the larger of the one-serving cost to buy and servings x food used.
    Without cost_of_food_used it falls back to estimated_cost x servings.
    """
    buy = Decimal(str(estimated_cost))

    if servings <= 1:
        total = buy
    elif cost_of_food_used is None:
        total = buy * servings
    else:
        total = max(buy, Decimal(str(cost_of_food_used)) * servings)

    return total.quantize(_CENT, rounding=ROUND_HALF_UP)