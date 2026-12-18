# Getting around your Excel models (Mac)

Your models are made by Ava on the research desk. The Excel files themselves stay exactly as they are. Each one is an .xlsx file in the bot folder (research_desk, or company/reports/steady once Part G is in). The quickest way in is the **Open in Excel** button on the Steady desk page of your home app. You can also double-click the file in Finder. If you don't have Excel, Numbers and Google Sheets will open it too, but the keyboard shortcuts below are for Excel.

## 1. The tabs are the map
The tabs at the bottom of the window are the sections of the model. Go left to right:
**Start Here → Income Statement → Balance Sheet → Cash Flow → Ratios → DCF → Learn**
- To move between tabs, click them, or press **Option + →** and **Option + ←**.
- If you can't see all the tabs, drag the little bar between the tabs and the scroll bar to the right, or right-click the arrows at the bottom-left to get a list of every tab.

## 2. Read the colors
- **Blue** numbers were typed in from the company's SEC filing.
- **Black** numbers are formulas (math done by Excel).
- **Green** numbers come from another tab.
- **Yellow** cells are guesses you can change.
- The gray **What it means** column explains every line in plain words.

## 3. See how a number is built
- Click any black number and look at the **formula bar** at the top (next to "fx"). It shows the math, for example `=B7-B10`.
- **Control + [** jumps to the cells that the formula uses, even when they're on another tab. Press **Control + G** and then **Return** to jump back.
- Go to **Formulas → Trace Precedents** to draw arrows to the cells it uses, and **Remove Arrows** to clear them.
- **Control + `** (the key above Tab) shows every formula on the sheet at once. Press it again to go back.

## 4. Move around fast
- **Command + ↓ / ↑** jumps to the bottom or top of a column of numbers.
- **Control + G** (or F5) goes to a cell: type `DCF!B5` and press Return.
- **Command + F** finds a word, like "free cash flow".
- To keep the headings visible while you scroll, go to **View → Freeze Top Row**, or Freeze Panes.
- **Command + scroll** or the slider at the bottom-right zooms in and out.

## 5. Play with the DCF safely
- First do **File → Save As** and add "-my-try" to the name, so the original stays clean.
- On the DCF tab, change a yellow cell (growth, or the discount rate) and watch "value per share" move. That shows you what you'd have to believe about the company. It isn't a price target.
- **Command + Z** undoes a change.

**Try this first (5 minutes):** open the Apple model, go to Income Statement, click Gross profit and read the formula bar. Press Control + [ to see where it comes from, then press Control + G and Return to come back.
