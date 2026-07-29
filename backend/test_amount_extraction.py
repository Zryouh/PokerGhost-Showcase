"""
V3 SPECTRAL - Amount Extraction Validation Script

Tests parser amount extraction on 10k real hands from database.
Success criteria: ≥90% extraction rate (amount > 0 for actions that should have amounts).
"""

import sys
import ast
from sqlalchemy import create_engine, func
from sqlalchemy.orm import sessionmaker
from parser import UnibetParser
from models import Hand
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Database connection (local SQLite for testing)
engine = create_engine('sqlite:///poker_ghost.db')
Session = sessionmaker(bind=engine)

def validate_amount_extraction(limit=10000):
    """
    Load hands from DB, parse with new parser, validate amount extraction.

    Returns:
        dict: Validation report with success rate and errors
    """
    session = Session()

    logger.info(f"Loading {limit} hands from database...")
    # Query only essential columns to avoid schema mismatch
    hands = session.query(Hand.id, Hand.raw_history).filter(Hand.raw_history.isnot(None)).limit(limit).all()

    if not hands:
        logger.error("No hands found in database!")
        return None

    logger.info(f"Loaded {len(hands)} hands. Starting validation...")

    stats = {
        'total_hands': len(hands),
        'total_actions': 0,
        'actions_with_amount': 0,
        'actions_requiring_amount': 0,  # BET, RAISE, CALL, ALL-IN, POST
        'amount_extracted': 0,
        'extraction_failures': [],
        'invalid_amounts': [],  # amount > stack or amount < 0
        'parsing_errors': 0
    }

    for i, hand_row in enumerate(hands):
        if (i + 1) % 1000 == 0:
            logger.info(f"Processed {i + 1}/{len(hands)} hands...")

        hand_id, raw_history = hand_row
        if not raw_history:
            continue

        try:
            # Extract 'hh' field from raw_history dict (stored as string)
            if raw_history.startswith('{'):
                # It's a stringified dict - extract 'hh' field
                try:
                    raw_dict = ast.literal_eval(raw_history)
                    hand_text = raw_dict.get('hh', '')
                    if not hand_text:
                        stats['parsing_errors'] += 1
                        continue
                except:
                    # If dict parsing fails, try using raw_history as-is
                    hand_text = raw_history
            else:
                hand_text = raw_history

            parser = UnibetParser(hand_text)
            parsed = parser.parse()

            if not parsed or 'actions' not in parsed:
                stats['parsing_errors'] += 1
                continue

            # Build player stack map for validation
            player_stacks = {p['name']: p['stack'] for p in parsed.get('players', [])}

            for action in parsed['actions']:
                stats['total_actions'] += 1
                move = action.get('move', '')
                amount = action.get('amount', 0.0)
                player_name = action.get('player', '')

                # Check if action requires amount
                if move in ('BET', 'RAISE', 'CALL', 'ALL-IN', 'POST'):
                    stats['actions_requiring_amount'] += 1

                    if amount > 0:
                        stats['amount_extracted'] += 1

                        # Validate amount against stack
                        player_stack = player_stacks.get(player_name, 0)
                        if amount > player_stack:
                            stats['invalid_amounts'].append({
                                'hand_id': hand_id,
                                'player': player_name,
                                'move': move,
                                'amount': amount,
                                'stack': player_stack,
                                'reason': 'amount > stack'
                            })
                        elif amount < 0:
                            stats['invalid_amounts'].append({
                                'hand_id': hand_id,
                                'player': player_name,
                                'move': move,
                                'amount': amount,
                                'reason': 'negative amount'
                            })
                    else:
                        stats['extraction_failures'].append({
                            'hand_id': hand_id,
                            'player': player_name,
                            'move': move,
                            'street': action.get('street', 'UNKNOWN'),
                            'raw_line': 'N/A'  # Would need to store line in action
                        })

                if amount > 0:
                    stats['actions_with_amount'] += 1

        except Exception as e:
            stats['parsing_errors'] += 1
            logger.error(f"Error parsing hand {hand_id}: {e}")

    session.close()

    # Calculate success rate
    if stats['actions_requiring_amount'] > 0:
        stats['success_rate'] = (stats['amount_extracted'] / stats['actions_requiring_amount']) * 100
    else:
        stats['success_rate'] = 0.0

    return stats


def print_report(stats):
    """Print detailed validation report."""
    if not stats:
        print("❌ No stats to report (no hands found)")
        return

    print("\n" + "="*70)
    print("V3 SPECTRAL - AMOUNT EXTRACTION VALIDATION REPORT")
    print("="*70)

    print(f"\n>> OVERALL STATS:")
    print(f"  Total Hands Tested:         {stats['total_hands']:,}")
    print(f"  Total Actions:              {stats['total_actions']:,}")
    print(f"  Actions with Amount:        {stats['actions_with_amount']:,}")
    print(f"  Parsing Errors:             {stats['parsing_errors']}")

    print(f"\n>> EXTRACTION PERFORMANCE:")
    print(f"  Actions Requiring Amount:   {stats['actions_requiring_amount']:,}")
    print(f"  Amount Extracted:           {stats['amount_extracted']:,}")
    print(f"  Extraction Failures:        {len(stats['extraction_failures']):,}")
    print(f"  Invalid Amounts:            {len(stats['invalid_amounts']):,}")

    success_rate = stats['success_rate']
    status_symbol = "[OK]" if success_rate >= 90 else "[WARN]" if success_rate >= 80 else "[FAIL]"

    print(f"\n{status_symbol} SUCCESS RATE: {success_rate:.2f}%")

    if success_rate >= 90:
        print("  -> GO FOR SPR/SIZING FEATURES!")
    elif success_rate >= 80:
        print("  -> MARGINAL - Consider improvements before V3 launch")
    else:
        print("  -> NO-GO - Extraction too unreliable for production")

    # Show sample failures (first 10)
    if stats['extraction_failures']:
        print(f"\n[!] SAMPLE EXTRACTION FAILURES (showing first 10):")
        for i, failure in enumerate(stats['extraction_failures'][:10], 1):
            print(f"  {i}. Hand {failure['hand_id']} | {failure['player']} | {failure['move']} on {failure['street']}")

    # Show invalid amounts (first 5)
    if stats['invalid_amounts']:
        print(f"\n[X] SAMPLE INVALID AMOUNTS (showing first 5):")
        for i, inv in enumerate(stats['invalid_amounts'][:5], 1):
            print(f"  {i}. Hand {inv['hand_id']} | {inv['player']} | {inv['move']}: {inv['amount']} ({inv['reason']})")

    print("\n" + "="*70)
    print("DECISION:")
    if success_rate >= 90:
        print("  [+] APPROVED - Deploy amount extraction to production")
        print("  [+] UNLOCK: SPR, Bet Sizing, GTO Comparison features")
    else:
        print("  [-] BLOCKED - Work around without amounts for V3")
        print("  [>] DEFER: Patch in V3.1 after improving parser")
    print("="*70 + "\n")


if __name__ == "__main__":
    # Get limit from command line (default 10000)
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10000

    logger.info(f"Starting validation with limit={limit}")
    stats = validate_amount_extraction(limit=limit)

    if stats:
        print_report(stats)

        # Exit with code 0 if success, 1 if failure
        exit_code = 0 if stats['success_rate'] >= 90 else 1
        sys.exit(exit_code)
    else:
        logger.error("Validation failed - no hands in database")
        sys.exit(1)
