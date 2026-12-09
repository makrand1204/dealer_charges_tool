## What I got wrong at the start

At the beginning, I included the phrase “who trades most expensively for the volume they do” in my initial plan. However, AI pointed out that comparing charges per crore could be misleading because options and futures calculate turnover differently. Options use premium turnover, while futures use the full traded value. I had to spend some time understanding what turnover actually meant and how I should use this metric. This delay was mainly because I needed to understand the concept better, not because of AI. I also made the mistake of trusting the sample output too much, even though the fieldwork notes mentioned that the prices and volumes had already been changed before I received the sheet.

## What I would remove

If I could make changes, I would remove the “charges per ₹1 crore turnover” measure. At first, I thought it would be a good way to compare how efficiently different dealers were trading. But later, I realised that it could give misleading results because options and futures calculate turnover differently. Also, even small trades could affect the ratio. Instead, I would keep the total charges and each dealer's share of the company's overall charges. I would only include performance comparisons in a future version when more suitable data is available.

## Where AI wasted time

One area where AI made the process take longer was improving the charges-to-turnover ratio. We spent time discussing different ways to make it more accurate, including setting a minimum turnover limit, before properly checking whether the measure was useful in the first place. I also had to go back and understand the meaning of turnover again. In the end, we removed the ratio completely. Some time was also spent testing unusual situations before checking the tool with an actual broker contract note or a more realistic dataset.

## Where AI helped

AI was useful when it came to building the calculator and anonymising the data. It also helped me create tests to check what happens when incorrect or incomplete data is entered. These tests actually helped identify some real problems. For example, one incorrectly formatted CSV row could affect the rows that came after it, and a spelling mistake in a rate key could cause a charge to be left out without showing an error. This made the testing process useful. AI also helped explain the assumptions and limitations of the tool more clearly. However, it could not confirm whether the charges were actually correct without seeing a real broker contract note.