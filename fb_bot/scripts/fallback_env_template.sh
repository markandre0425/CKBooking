#!/usr/bin/env bash
set -euo pipefail

cat <<'EOF'
# --- FB fallback templates (customize freely) ---
FB_FALLBACK_PRICING_TEXT=Rates start at 1,500/night (weekday) and 1,800/night (weekend) for 2 pax. Additional adult is +500 weekday or +600 weekend.
FB_FALLBACK_LOCATION_TEXT=
FB_FALLBACK_PAYMENT_TEXT=We accept GCash and bank transfer po. Once dates are confirmed, I'll send payment details right away.
FB_FALLBACK_AVAILABILITY_PROMPT_TEXT=Share your exact check-in and check-out dates po and I'll confirm availability right away.
FB_FALLBACK_UNAVAILABLE_WITH_NEXT_TEXT=Booked na po ang {checkin} to {checkout}. Next available is {next_checkin} to {next_checkout}. If okay po sa inyo, I can help reserve that slot now.
FB_FALLBACK_UNAVAILABLE_NO_NEXT_TEXT=Booked na po ang {checkin} to {checkout}. Share niyo po preferred backup dates and I'll check agad.
FB_FALLBACK_GENERAL_TEXT=Noted po. I got your message and I can help with rates, availability, booking, and payment details.
EOF
