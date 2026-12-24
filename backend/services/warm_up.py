"""Collects the slow, shared lists when the backend starts, so the first visitor does not wait for them."""
import logging
import threading

from services import call_record, expert_views, ipo_research, market_table, market_trends, signal_engine, stock_search

logger = logging.getLogger(__name__)


def warm_up() -> None:
    def work() -> None:
        try:
            stock_search.build_index()  # search works at once, sorted by size a few seconds later
            market_table.get_market_table()
            stock_search.build_index()
            market_trends.price_trends()
            signal_engine.get_snapshot()
            ipo_research.ranked()  # starts reading any new prospectus
            expert_views.get_experts()
            expert_views.update_record()
        except Exception as error:
            logger.warning("Warm-up stopped: %s", type(error).__name__)
        call_record.keep_recording()
    threading.Thread(target=work, daemon=True).start()
