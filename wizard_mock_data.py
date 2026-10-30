"""
Static mock data for the new Test Case Generator wizard UI.
Used only for UI development; will be replaced by live Jira/ChromaDB data later.
"""

MOCK_PROJECTS = [
    {"key": "AC", "name": "Atlas Commerce", "desc": "Storefront, checkout, and customer experience.",
     "features": 8, "stories": 42, "updated": "Updated 2 hours ago"},
    {"key": "AM", "name": "Atlas Mobile", "desc": "The shopping experience, built for mobile.",
     "features": 6, "stories": 31, "updated": "Updated 4 hours ago"},
    {"key": "MP", "name": "Merchant Portal", "desc": "Tools that help merchants manage their business.",
     "features": 5, "stories": 28, "updated": "Updated yesterday"},
    {"key": "PP", "name": "Payments Platform", "desc": "Secure payment processing and reconciliation.",
     "features": 7, "stories": 36, "updated": "Updated yesterday"},
    {"key": "IA", "name": "Identity & Access", "desc": "Authentication, permissions, and account security.",
     "features": 4, "stories": 19, "updated": "Synced Oct 26, 2026"},
    {"key": "FH", "name": "Fulfillment Hub", "desc": "Inventory, shipping, and delivery operations.",
     "features": 5, "stories": 24, "updated": "Synced Oct 23, 2026"},
]

MOCK_FEATURES = {
    "AC": [
        {"key": "AC-F153", "name": "Checkout & payments", "desc": "Cart checkout, discounts, and payment processing",
         "stories": 5, "coverage": 0.60, "status": "In progress"},
        {"key": "AC-F101", "name": "Product catalog", "desc": "Product discovery, filtering, and product details",
         "stories": 8, "coverage": 0.88, "status": "In progress"},
        {"key": "AC-F132", "name": "Shopping cart", "desc": "Cart management and saved items",
         "stories": 6, "coverage": 0.83, "status": "In progress"},
        {"key": "AC-F154", "name": "Customer accounts", "desc": "Profiles, addresses, and account preferences",
         "stories": 7, "coverage": 0.71, "status": "In progress"},
        {"key": "AC-F129", "name": "Order management", "desc": "Order tracking, cancellations, and returns",
         "stories": 5, "coverage": 0.80, "status": "In progress"},
        {"key": "AC-F106", "name": "Search & recommendations", "desc": "Search relevance and personalized suggestions",
         "stories": 4, "coverage": 0.92, "status": "In progress"},
        {"key": "AC-F197", "name": "Reviews & ratings", "desc": "Customer feedback and product ratings",
         "stories": 3, "coverage": 0.67, "status": "In progress"},
        {"key": "AC-F108", "name": "Notifications", "desc": "Email and in-app transactional notifications",
         "stories": 4, "coverage": 0.75, "status": "In progress"},
    ]
}

MOCK_GENERATED_TESTS = [
    {"id": "TC-AC142-01", "title": "Apply a valid discount code",
     "preconditions": "Signed in; cart subtotal >= $100.",
     "steps": "1. Open checkout\n2. Enter SAVE10\n3. Select Apply",
     "test_data": "Code: SAVE10 | Discount: 10%",
     "expected": "Discount of $10 applied. Order subtotal becomes $90.",
     "priority": "High", "type": "Functional"},
    {"id": "TC-AC142-02", "title": "Reject an expired discount code",
     "preconditions": "Cart has eligible items; code has expired.",
     "steps": "1. Open checkout\n2. Enter EXPIRED10\n3. Select Apply",
     "test_data": "Code: EXPIRED10 | Expired: Oct 1",
     "expected": "Show 'This code has expired'. Order total is unchanged.",
     "priority": "High", "type": "Negative"},
    {"id": "TC-AC142-03", "title": "Reject an invalid discount code",
     "preconditions": "Cart has at least one item.",
     "steps": "1. Open checkout\n2. Enter NOTACODE\n3. Select Apply",
     "test_data": "Code: NOTACODE",
     "expected": "Show 'Invalid discount code'. No discount is applied.",
     "priority": "High", "type": "Negative"},
    {"id": "TC-AC142-04", "title": "Prevent multiple active discount codes",
     "preconditions": "SAVE10 is already applied to the cart.",
     "steps": "1. Enter WELCOME20\n2. Select Apply\n3. Inspect totals",
     "test_data": "Active: SAVE10 | New: WELCOME20",
     "expected": "Original code remains active. Discounts are not stacked.",
     "priority": "Medium", "type": "Functional"},
    {"id": "TC-AC142-05", "title": "Validate minimum order boundary",
     "preconditions": "SAVE10 requires order subtotal of $50.",
     "steps": "1. Set subtotal to $49.99\n2. Apply SAVE10\n3. Repeat at $50",
     "test_data": "Subtotals: $49.99 / $50.00",
     "expected": "Reject below $50; apply the discount at exactly $50.",
     "priority": "Medium", "type": "Boundary"},
    {"id": "TC-AC142-06", "title": "Remove an applied discount code",
     "preconditions": "SAVE10 is applied to a $100 cart.",
     "steps": "1. Select Remove code\n2. Inspect subtotal\n3. Check order total",
     "test_data": "Code: SAVE10 | Subtotal: $100",
     "expected": "Discount is removed. Original $100 subtotal is restored.",
     "priority": "Low", "type": "Functional"},
]

MOCK_GENERATION_STEPS = [
    {"name": "Retrieving requirements", "detail": "Story details and 3 acceptance criteria loaded"},
    {"name": "Analyzing related stories", "detail": "4 stories in Checkout & payments analyzed"},
    {"name": "Generating test cases", "detail": "Building positive, negative, and boundary scenarios"},
    {"name": "Validating results", "detail": "Check completeness, clarity, and duplicate coverage"},
    {"name": "Saving", "detail": "Prepare a draft for review before approving and saving"},
]

MOCK_EXISTING_TESTS = {
    "AC-141": [
        {"id": "TC-AC141-01", "title": "Complete payment with a saved card",
         "preconditions": "Signed in, a valid card is saved.",
         "steps": "1. Open checkout\n2. Select saved card\n3. Confirm payment",
         "test_data": "Visa **** 4242 | Amount: $100",
         "expected": "Payment succeeds and an order confirmation is shown.",
         "priority": "High", "type": "Functional"},
        {"id": "TC-AC141-02", "title": "Display only the customer's cards",
         "preconditions": "Two customer accounts have saved cards.",
         "steps": "1. Sign in as customer A\n2. Open payment options\n3. Inspect saved cards",
         "test_data": "Customer A / B | Distinct cards",
         "expected": "Only customer A's cards are visible and selectable.",
         "priority": "High", "type": "Security"},
        {"id": "TC-AC141-03", "title": "Handle a declined saved card",
         "preconditions": "Cart ready; saved card will be declined.",
         "steps": "1. Select declined card\n2. Confirm payment\n3. Inspect cart",
         "test_data": "Visa **** 0002 | Decline scenario",
         "expected": "Show payment error. Preserve all cart items.",
         "priority": "High", "type": "Negative"},
        {"id": "TC-AC141-04", "title": "Reject an expired saved card",
         "preconditions": "Customer has an expired card on file.",
         "steps": "1. Open payment options\n2. Select expired card\n3. Attempt payment",
         "test_data": "Expiry: 09/28",
         "expected": "Expired card cannot be used. Prompt to update details.",
         "priority": "Medium", "type": "Negative"},
    ]
}

MOCK_STORIES = {
    "AC-F153": [
        {"id": "AC-141", "title": "Pay with a saved card", "in_db": True, "status": "Done", "tests": 8,
         "version": "Approved - Version 2",
         "ac": ["Only saved cards for this account are shown.", "Successful payment creates an order.",
                "Payment failures preserve the cart."]},
        {"id": "AC-142", "title": "Apply a discount code at checkout", "in_db": True, "status": "In progress", "tests": 0,
         "ac": ["Valid codes update the order total.", "Invalid or expired codes show a clear error.",
                "Only one code can be applied per order."]},
        {"id": "AC-143", "title": "Recover a failed payment", "in_db": False, "status": "To do", "tests": 0,
         "ac": ["User is shown a retry option after a failed payment.", "Cart contents are preserved after failure."]},
        {"id": "AC-144", "title": "View tax and order total", "in_db": True, "status": "Done", "tests": 6,
         "ac": ["Tax is calculated based on shipping address.", "Order total updates when address changes."]},
        {"id": "AC-145", "title": "Receive order confirmation", "in_db": True, "status": "In progress", "tests": 4,
         "ac": ["Confirmation email is sent after successful payment.", "Order confirmation page shows order number."]},
    ]
}
