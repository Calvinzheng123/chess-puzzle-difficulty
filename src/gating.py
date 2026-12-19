"""Return game, puzzle, and neutral prior shares for scalars or arrays."""


def shares(method, n, games, puzzles, g_mass, p_mass, k=50):
    if method == "count":
        g = k / (k + n)
        p = 1 - g
        g = g * (games > 0)
        p = p * (puzzles > 0)
    elif method == "theme":
        g = games / (games + puzzles + 3)
        p = puzzles / (games + puzzles + 3)
    elif method == "confidence":
        g = g_mass / (g_mass + p_mass + 3)
        p = p_mass / (g_mass + p_mass + 3)
    else:
        raise ValueError("Unknown weighting")
    return g, p, 1 - g - p


def blend(method, n, evidence):
    g, p, prior = shares(
        method,
        n,
        evidence["opportunities"],
        evidence["n"] - evidence["opportunities"],
        evidence["game_mass"],
        evidence["puzzle_mass"],
    )
    score = (
        g * (evidence["game"] or 0.5) + p * (evidence["weakness"] or 0.5) + prior * 0.5
    )
    return score, dict(game=g, puzzles=p, prior=prior)
