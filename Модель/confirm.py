from experiments import Config, DATA, series, summarize, save


def main():
    all_rows = []
    summaries = []
    for fleet in [42, 43, 44]:
        rows = series(f"m3_{fleet}", Config(fleet, 3), 100, 3030000)
        all_rows.extend(rows)
        result = summarize(rows)
        summaries.append(result)
        print(fleet, result["p_loss_hi"], result["d_active_hi"], flush=True)
    save(DATA / "Проверка_m3.csv", all_rows)
    save(DATA / "Сводка_m3.csv", summaries)


if __name__ == "__main__":
    main()
