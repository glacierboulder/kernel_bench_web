"""Example only. Use for a symmetric Boolean and justify the control separately."""


def run(args):
    seed = args["seed"]
    control = args["parameters"]["control"]
    operation = dict(seed["operation"])
    left, right = operation["args"]
    operation["args"] = [right, left]
    return [
        {
            "purpose": "regression",
            "operation": operation,
            "coverage": "Swap the two operands of a symmetric Boolean.",
        },
        {
            "purpose": "protection",
            "edits": control["edits"],
            "preconditions": control["preconditions"],
            "assertions": control["assertions"],
        },
    ]
