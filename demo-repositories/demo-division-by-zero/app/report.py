from app.stats import average


def build_report(scores_by_class):
    report = {}
    for name, scores in scores_by_class.items():
        report[name] = average(scores)
    return report
