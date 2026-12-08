# Webhook Reconciliation Drill

**A green webhook handler doesn't mean the ledger is right.** Run this offline drill to find a missed refund, replay it, and check that the ledger is back in sync.

```sh
python3 reconcile.py                        # drift: exit 1
python3 reconcile.py webhook-replayed.json # reconciled: exit 0
python3 -m unittest -v
```

Requires Python 3.8+; no packages, account, network, or credentials. Run from the repository root. Invalid input exits 2.

| What happened | Webhook net | Provider net |
| --- | ---: | ---: |
| Refund arrived before the capture, capture was delivered twice, and one refund never arrived | 950¢ | 700¢ |
| Missing refund replayed | 700¢ | 700¢ |

The ledger counts each immutable capture or refund once. Refunds subtract in integer cents even if they arrive before captures. Repeated delivery IDs and alternate delivery IDs for the same operation do not change the ledger. Conflicting data under a reused ID is rejected. The independent snapshot checks both amounts and operation IDs, so offsetting omissions do not disappear into a zero delta.

Try removing both a capture and an equal refund from an event stream: the reconciliation should fail even when the net still matches. To use custom synthetic inputs: `python3 reconcile.py EVENTS.json PROVIDER.json`. See the included JSON files for the two schemas.

[Stripe’s webhook docs](https://docs.stripe.com/webhooks) explain retries and event ordering. The [Stripe Checkout sample](https://github.com/stripe-samples/checkout-one-time-payments) demonstrates accepting a payment; [dj-stripe](https://github.com/dj-stripe/dj-stripe) synchronizes Stripe objects into Django. This drill is deliberately narrower: find and explain delivery drift offline.

This is not a Stripe webhook adapter or a production ledger. IDs and amounts are invented, and provider snapshots are simulated. Real systems need authenticated delivery, persistent transactional deduplication, snapshots at comparable cutoffs, and separate reconciliation per currency. This single-currency example models settled captures/refunds only; it does not reconstruct mutable payment status or model disputes, pending refunds, fees, or currency conversion.
