from __future__ import annotations

import argparse
import json
import os
import sys

from shahid_index.config import load_settings
from shahid_index.pipeline import Indexer, PipelineError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="فهرس شاهد للبيانات الوصفية والبوسترات والشعارات والخلفيات الرسمية."
    )
    parser.add_argument(
        "--mode",
        choices=("smoke", "backfill", "daily", "export", "validate"),
        default="backfill",
        help="وضع التشغيل",
    )
    parser.add_argument("--max-titles", type=int, default=None, help="أقصى عدد عناوين تُفهرس في هذا التشغيل")
    parser.add_argument(
        "--with-episodes",
        dest="with_episodes",
        action="store_true",
        default=True,
        help="جلب المواسم والحلقات (افتراضي)",
    )
    parser.add_argument(
        "--no-episodes",
        dest="with_episodes",
        action="store_false",
        help="تخطي جلب الحلقات لتسريع التشغيل",
    )
    parser.add_argument(
        "--tmdb",
        dest="tmdb",
        action="store_true",
        default=None,
        help="تفعيل مطابقة TMDB عند توفر TMDB_API_KEY",
    )
    parser.add_argument(
        "--no-tmdb",
        dest="tmdb",
        action="store_false",
        help="تعطيل مطابقة TMDB حتى عند توفر TMDB_API_KEY",
    )
    parser.add_argument("--json", action="store_true", help="اطبع ملخصاً بصيغة JSON")
    parser.add_argument("--pause", type=float, default=None, help="فاصل لطيف بين الطلبات بالثواني")
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="عدد العمال المتوازيين بلطف (افتراضي 6)",
    )
    parser.add_argument(
        "--time-budget-minutes",
        type=float,
        default=None,
        help="ميزانية وقت التشغيل بالدقائق؛ 0 تعني بلا حد",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.mode == "validate":
        from shahid_index.validate import main as validate_main

        validate_argv = ["--json"] if args.json else []
        return validate_main(validate_argv)

    settings = load_settings(
        mode=args.mode,
        max_titles=args.max_titles,
        with_episodes=args.with_episodes,
        tmdb=args.tmdb,
        pause=args.pause,
        workers=args.workers,
        time_budget_minutes=args.time_budget_minutes,
    )
    indexer = Indexer(settings)
    try:
        result = indexer.run()
    except PipelineError as exc:
        print(f"فشل الفحص: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"خطأ غير متوقع: {exc}", file=sys.stderr)
        return 1

    write_step_summary(result)

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    if args.mode == "smoke":
        print("فحص شاهد ناجح.")
        print(f"فروع الخريطة: {result.get('sitemap_children')}")
        print(f"خرائط عربية للفهرسة: {result.get('arabic_sitemaps')}")
        print(f"عنوان التجربة: {result.get('smoke_movie_title')} ({result.get('smoke_movie_id')})")
        return 0

    print(f"الوضع: {result.get('mode')}")
    print(f"العناوين المفهرسة الآن: {result.get('indexed_titles', 0)}")
    print(f"إجمالي العناوين في الفهرس: {result.get('titles', 0)}")
    if "episodes_before" in result:
        print(f"الحلقات قبل التشغيل: {result.get('episodes_before')}")
        print(f"الحلقات بعد التشغيل: {result.get('episodes_after')}")
        print(f"معرّفات عُلّمت غير متاحة: {result.get('marked_unavailable', 0)}")
        print(f"الوقت المستغرق: {result.get('elapsed_seconds', 0)} ثانية")
    if result.get("time_budget_hit"):
        print("توقفت الفهرسة بعد بلوغ ميزانية الوقت، وحُفظت الحالة للمتابعة لاحقاً.")
    if "pending_resolve" in result:
        print(f"معرّفات بانتظار الحل: {result.get('pending_resolve')}")
        print(f"عناوين بانتظار التفاصيل: {result.get('pending_index')}")
        print(f"اكتمل الاكتشاف: {'نعم' if result.get('discovery_complete') else 'لا'}")
    print(f"تغيّر المحتوى: {'نعم' if result.get('changed') else 'لا'}")
    if not settings.tmdb_enabled:
        print("ملاحظة: أضف TMDB_API_KEY لتفعيل المطابقة الاختيارية مع TMDB.")
    return 0


def write_step_summary(result: dict) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    lines = [
        "## Shahid index run",
        "",
        f"- Mode: `{result.get('mode')}`",
        f"- Titles indexed: {result.get('indexed_titles', 0)}",
        f"- Episodes before: {result.get('episodes_before', 'n/a')}",
        f"- Episodes after: {result.get('episodes_after', 'n/a')}",
        f"- Ids marked unavailable: {result.get('marked_unavailable', 0)}",
        f"- Time used: {result.get('elapsed_seconds', 0)} seconds",
        f"- Time budget reached: {'yes' if result.get('time_budget_hit') else 'no'}",
        f"- Pending resolve: {result.get('pending_resolve', 'n/a')}",
        f"- Pending index: {result.get('pending_index', 'n/a')}",
        "",
    ]
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())
