"""PySpark job: daily merchant risk signals from the raw authorization log.

Runs on a laptop (local[*]) or unchanged on Databricks. Produces one row per
merchant per day with volume, small-ticket card-not-present activity, shared
device counts and a rolling 28-day z-score that flags volume anomalies, the
classic signature of a card-testing attack.

Usage:
    spark-submit spark/merchant_risk_signals.py --src data/raw --out data/features
    python spark/merchant_risk_signals.py --src data/raw --out data/features --load
"""

from __future__ import annotations

import argparse
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F


def build_signals(txns: DataFrame) -> DataFrame:
    txns = (txns
            .withColumn("txn_date", F.to_date("txn_ts"))
            .withColumn("is_cnp", F.col("entry_mode").isin("card_not_present", "tokenized_wallet"))
            .withColumn("is_small_cnp", F.col("is_cnp") & (F.col("amount") < 5)))

    # devices seen on 3+ different cards in a day are a strong fraud-ring indicator
    shared_devices = (txns.where(F.col("device_id").isNotNull())
                      .groupBy("txn_date", "device_id")
                      .agg(F.countDistinct("card_id").alias("cards_on_device"))
                      .where(F.col("cards_on_device") >= 3)
                      .select("txn_date", "device_id", F.lit(True).alias("is_shared_device")))
    txns = txns.join(shared_devices, ["txn_date", "device_id"], "left").fillna({"is_shared_device": False})

    daily = (txns.groupBy("merchant_id", "txn_date")
             .agg(F.count("*").alias("txn_count"),
                  F.countDistinct("card_id").alias("distinct_cards"),
                  F.sum(F.col("is_small_cnp").cast("int")).alias("small_cnp_txns"),
                  F.sum(F.col("is_shared_device").cast("int")).alias("shared_device_txns"),
                  F.avg(F.when(F.col("auth_status") == "declined", 1).otherwise(0)).alias("decline_rate"),
                  F.round(F.avg("amount"), 2).alias("avg_amount")))

    # trailing 28-day baseline, excluding the current day
    days = lambda n: n * 86400  # noqa: E731
    w = (Window.partitionBy("merchant_id")
         .orderBy(F.col("txn_date").cast("timestamp").cast("long"))
         .rangeBetween(-days(28), -1))
    daily = (daily
             .withColumn("baseline_mean", F.avg("txn_count").over(w))
             .withColumn("baseline_std", F.stddev_samp("txn_count").over(w))
             .withColumn("volume_zscore",
                         F.round((F.col("txn_count") - F.col("baseline_mean"))
                                 / F.greatest(F.col("baseline_std"), F.lit(1.0)), 2))
             .withColumn("small_cnp_share", F.round(F.col("small_cnp_txns") / F.col("txn_count"), 4))
             .withColumn("is_anomaly",
                         (F.col("volume_zscore") >= 3)
                         | ((F.col("small_cnp_txns") >= 5) & (F.col("small_cnp_share") >= 0.5))
                         | (F.col("shared_device_txns") >= 3)))
    return daily.drop("baseline_std").orderBy("txn_date", "merchant_id")


def main(argv=None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--src", type=Path, default=Path("data/raw"))
    p.add_argument("--out", type=Path, default=Path("data/features"))
    p.add_argument("--load", action="store_true", help="also load the result into Postgres (schema ml)")
    a = p.parse_args(argv)

    spark = (SparkSession.builder.appName("payguard-merchant-risk-signals")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.shuffle.partitions", "8")
             .config("spark.ui.showConsoleProgress", "false")
             .getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    txns = spark.read.csv(str(a.src / "transactions.csv"), header=True, inferSchema=True)
    signals = build_signals(txns)
    out = a.out / "merchant_daily_signals"
    signals.write.mode("overwrite").parquet(str(out))
    n, anomalies = signals.count(), signals.where("is_anomaly").count()
    print(f"wrote {n:,} merchant-days ({anomalies:,} anomalies) to {out}")

    if a.load:
        import pandas as pd

        from payguard.db import engine
        pdf = pd.read_parquet(out)
        with engine().begin() as conn:
            conn.exec_driver_sql("create schema if not exists ml")
        pdf.to_sql("merchant_daily_signals", engine(), schema="ml", if_exists="replace", index=False,
                   chunksize=20_000, method="multi")
        print(f"loaded ml.merchant_daily_signals ({len(pdf):,} rows)")
    spark.stop()


if __name__ == "__main__":
    main()
