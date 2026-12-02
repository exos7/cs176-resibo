<script lang="ts">
	import { onMount } from "svelte";
	import { env } from "$env/dynamic/public";

	type ScanSummary = {
		id: number;
		created_at: string;
		store: string | null;
		date: string | null;
		total: number | null;
		category: string | null;
	};
	type Receipt = ScanSummary & { month: string; day: number };
	type CategoryRow = {
		name: string;
		spent: number;
		count: number;
		budget: number | null;
	};

	const API_URL: string = env.PUBLIC_API_URL ?? "http://localhost:8000";
	const UNCATEGORIZED = "Uncategorized";
	const TREND_MONTHS = 6;

	let scans: ScanSummary[] = $state([]);
	let categories: string[] = $state([]);
	let budgets: Record<string, number> = $state({});
	let loading = $state(true);
	let error = $state("");
	let selectedMonth = $state(monthKey(new Date()));

	let editingBudgets = $state(false);
	let budgetDraft: Record<string, string> = $state({});
	let savingBudgets = $state(false);
	let budgetError = $state("");

	let hoveredBar: number | null = $state(null);

	onMount(() => {
		void load();
	});

	async function load(): Promise<void> {
		loading = true;
		error = "";
		try {
			const [s, c, b] = await Promise.all(
				["/scans", "/categories", "/budgets"].map(
					async (path) => {
						const res = await fetch(
							`${API_URL}${path}`,
						);
						if (!res.ok)
							throw new Error(
								`Could not load dashboard data (${res.status}).`,
							);
						return res.json();
					},
				),
			);
			scans = s;
			categories = c;
			budgets = b;
		} catch (e) {
			error = describeError(e);
		} finally {
			loading = false;
		}
	}

	function describeError(e: unknown): string {
		return e instanceof TypeError
			? `Could not reach the server at ${API_URL}. Is the backend running?`
			: e instanceof Error
				? e.message
				: String(e);
	}

	// ---------- Dates ----------
	function monthKey(d: Date): string {
		return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
	}

	function shiftMonth(key: string, delta: number): string {
		const [y, m] = key.split("-").map(Number);
		return monthKey(new Date(y, m - 1 + delta, 1));
	}

	function monthLabel(
		key: string,
		style: "long" | "short" = "long",
	): string {
		const [y, m] = key.split("-").map(Number);
		return new Date(y, m - 1, 1).toLocaleDateString("en-PH", {
			month: style,
			...(style === "long" ? { year: "numeric" } : {}),
		});
	}

	/**
	 * Read the date printed on the receipt. Philippine receipts print MM/DD,
	 * so that is assumed unless the first number can only be a day.
	 */
	function parseReceiptDate(text: string | null): Date | null {
		if (!text) return null;
		let y: number, m: number, d: number;
		let match = text.match(/^(\d{4})[/-](\d{1,2})[/-](\d{1,2})$/);
		if (match) {
			[y, m, d] = [+match[1], +match[2], +match[3]];
		} else if (
			(match = text.match(
				/^(\d{1,2})[/-](\d{1,2})[/-](\d{2}|\d{4})$/,
			))
		) {
			[m, d, y] = [+match[1], +match[2], +match[3]];
			if (m > 12) [m, d] = [d, m];
			if (y < 100) y += 2000;
		} else {
			return null;
		}
		const date = new Date(y, m - 1, d);
		// Reject impossible dates (e.g. 02/31) and dates in the future
		if (
			date.getMonth() !== m - 1 ||
			date.getDate() !== d ||
			date > new Date()
		)
			return null;
		return date;
	}

	function receiptDate(scan: ScanSummary): Date {
		// Fall back to when it was scanned (stored in UTC) if OCR missed the date
		return (
			parseReceiptDate(scan.date?.trim() ?? null) ??
			new Date(scan.created_at.replace(" ", "T") + "Z")
		);
	}

	// ---------- Derived data ----------
	let receipts: Receipt[] = $derived(
		scans.map((s) => {
			const d = receiptDate(s);
			return { ...s, month: monthKey(d), day: d.getDate() };
		}),
	);

	let monthOptions: string[] = $derived.by(() => {
		const set = new Set(receipts.map((r) => r.month));
		set.add(monthKey(new Date()));
		return [...set].sort().reverse();
	});

	let monthReceipts = $derived(
		receipts.filter((r) => r.month === selectedMonth),
	);
	let prevMonthReceipts = $derived(
		receipts.filter(
			(r) => r.month === shiftMonth(selectedMonth, -1),
		),
	);

	const sum = (rs: Receipt[]) =>
		rs.reduce((acc, r) => acc + (r.total ?? 0), 0);

	let spent = $derived(sum(monthReceipts));
	let prevSpent = $derived(sum(prevMonthReceipts));
	let missingTotals = $derived(
		monthReceipts.filter((r) => r.total == null).length,
	);
	let totalBudget = $derived(
		Object.values(budgets).reduce((a, b) => a + b, 0),
	);
	let budgetedSpent = $derived(
		monthReceipts
			.filter((r) => r.category && r.category in budgets)
			.reduce((acc, r) => acc + (r.total ?? 0), 0),
	);

	let categoryRows: CategoryRow[] = $derived.by(() => {
		const rows = new Map<string, CategoryRow>();
		for (const name of categories) {
			rows.set(name, {
				name,
				spent: 0,
				count: 0,
				budget: budgets[name] ?? null,
			});
		}
		for (const r of monthReceipts) {
			const name = r.category || UNCATEGORIZED;
			if (!rows.has(name))
				rows.set(name, {
					name,
					spent: 0,
					count: 0,
					budget: budgets[name] ?? null,
				});
			const row = rows.get(name)!;
			row.spent += r.total ?? 0;
			row.count += 1;
		}
		// Show categories that have spending or a budget, biggest spend first
		return [...rows.values()]
			.filter((row) => row.count > 0 || row.budget != null)
			.sort(
				(a, b) =>
					b.spent - a.spent ||
					(b.budget ?? 0) - (a.budget ?? 0),
			);
	});

	// One shared scale so every bar in the list is comparable
	let categoryScale = $derived(
		Math.max(
			1,
			...categoryRows.map((r) =>
				Math.max(r.spent, r.budget ?? 0),
			),
		),
	);

	let trend = $derived.by(() => {
		const months = Array.from({ length: TREND_MONTHS }, (_, i) =>
			shiftMonth(selectedMonth, i - (TREND_MONTHS - 1)),
		);
		return months.map((month) => {
			const rs = receipts.filter((r) => r.month === month);
			return { month, spent: sum(rs), count: rs.length };
		});
	});
	let trendMax = $derived(Math.max(1, ...trend.map((t) => t.spent)));

	let topStores = $derived.by(() => {
		const stores = new Map<
			string,
			{ name: string; spent: number; count: number }
		>();
		for (const r of monthReceipts) {
			const name = r.store?.trim() || "Unknown store";
			const key = name.toLowerCase();
			const entry = stores.get(key) ?? {
				name,
				spent: 0,
				count: 0,
			};
			entry.spent += r.total ?? 0;
			entry.count += 1;
			stores.set(key, entry);
		}
		return [...stores.values()]
			.sort((a, b) => b.spent - a.spent)
			.slice(0, 5);
	});

	// ---------- Budgets ----------
	function startBudgetEdit(): void {
		budgetDraft = Object.fromEntries(
			categories.map((c) => [
				c,
				budgets[c] == null ? "" : String(budgets[c]),
			]),
		);
		budgetError = "";
		editingBudgets = true;
	}

	async function saveBudgets(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		const payload: Record<string, number | null> = {};
		for (const [category, raw] of Object.entries(budgetDraft)) {
			const value = String(raw ?? "").trim();
			if (value === "") {
				payload[category] = null;
				continue;
			}
			const n = Number(value);
			if (!Number.isFinite(n) || n < 0) {
				budgetError = `Enter a valid amount for ${category}, or leave it blank.`;
				return;
			}
			payload[category] = n;
		}

		savingBudgets = true;
		budgetError = "";
		try {
			const res = await fetch(`${API_URL}/budgets`, {
				method: "PUT",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify(payload),
			});
			if (!res.ok)
				throw new Error(
					`Could not save budgets (${res.status}).`,
				);
			budgets = await res.json();
			editingBudgets = false;
		} catch (e) {
			budgetError = describeError(e);
		} finally {
			savingBudgets = false;
		}
	}

	function peso(amount: number | null): string {
		return amount == null
			? "—"
			: amount.toLocaleString("en-PH", {
					style: "currency",
					currency: "PHP",
				});
	}

	function pct(value: number, max: number): string {
		return `${Math.min(100, (value / max) * 100)}%`;
	}
</script>

<svelte:head>
	<title>Dashboard · RESIBO</title>
</svelte:head>

<section class="heading">
	<h1>Dashboard</h1>
	<label class="month-picker">
		<span class="sr-only">Month</span>
		<select bind:value={selectedMonth} disabled={loading}>
			{#each monthOptions as m}
				<option value={m}>{monthLabel(m)}</option>
			{/each}
		</select>
	</label>
</section>

{#if loading}
	<p class="notice" aria-live="polite">Loading dashboard...</p>
{:else if error}
	<p class="error" role="alert">{error}</p>
	<button type="button" onclick={load}>Retry</button>
{:else}
	<section class="tiles">
		<div class="tile">
			<span class="tile-label">Spent</span>
			<strong class="tile-value">{peso(spent)}</strong>
			{#if prevSpent > 0}
				<span class="tile-sub">
					{spent >= prevSpent ? "▲" : "▼"}
					{peso(Math.abs(spent - prevSpent))} vs last
					month
				</span>
			{:else}
				<span class="tile-sub">
					No spending last month
				</span>
			{/if}
		</div>
		<div class="tile">
			<span class="tile-label">Receipts</span>
			<strong class="tile-value">
				{monthReceipts.length}
			</strong>
			<span class="tile-sub">
				{monthReceipts.length
					? `${peso(spent / Math.max(1, monthReceipts.length - missingTotals))} average`
					: "None this month"}
			</span>
		</div>
		<div class="tile">
			<span class="tile-label">Budget left</span>
			{#if totalBudget > 0}
				<strong
					class="tile-value"
					class:over={budgetedSpent > totalBudget}
				>
					{peso(totalBudget - budgetedSpent)}
				</strong>
				<span class="tile-sub">
					of {peso(totalBudget)} budgeted
				</span>
			{:else}
				<strong class="tile-value muted">—</strong>
				<span class="tile-sub">No budgets set</span>
			{/if}
		</div>
	</section>

	<section class="card">
		<div class="card-heading">
			<h2>Spending by category</h2>
			{#if !editingBudgets}
				<button type="button" onclick={startBudgetEdit}>
					Set budgets
				</button>
			{/if}
		</div>

		{#if editingBudgets}
			<form class="budget-form" onsubmit={saveBudgets}>
				<p class="hint">
					Monthly limit per category. Leave blank
					for no budget.
				</p>
				{#each categories as c}
					<label>
						<span>{c}</span>
						<input
							type="number"
							min="0"
							step="0.01"
							placeholder="No budget"
							bind:value={
								budgetDraft[c]
							}
						/>
					</label>
				{/each}
				{#if budgetError}
					<p class="error" role="alert">
						{budgetError}
					</p>
				{/if}
				<div class="form-actions">
					<button
						type="submit"
						class="primary"
						disabled={savingBudgets}
					>
						{savingBudgets
							? "Saving..."
							: "Save budgets"}
					</button>
					<button
						type="button"
						onclick={() =>
							(editingBudgets = false)}
						disabled={savingBudgets}
					>
						Cancel
					</button>
				</div>
			</form>
		{:else if categoryRows.length === 0}
			<p class="empty">
				No spending recorded for {monthLabel(
					selectedMonth,
				)}.
			</p>
		{:else}
			<ul class="categories">
				{#each categoryRows as row (row.name)}
					{@const over =
						row.budget != null &&
						row.spent > row.budget}
					<li>
						<div class="cat-line">
							<span class="cat-name">
								{row.name}
							</span>
							<span
								class="cat-amount"
							>
								{peso(
									row.spent,
								)}
								{#if row.budget != null}
									<span
										class="muted"
									>
										/
										{peso(
											row.budget,
										)}
									</span>
								{/if}
							</span>
						</div>
						<div
							class="track"
							role="img"
							aria-label={`${row.name}: ${peso(row.spent)} spent${row.budget != null ? ` of ${peso(row.budget)} budget` : ""}`}
							title={`${row.count} receipt${row.count === 1 ? "" : "s"}`}
						>
							{#if row.spent > 0}
								<div
									class="fill"
									class:over
									style:width={pct(
										row.spent,
										categoryScale,
									)}
								></div>
							{/if}
							{#if row.budget != null}
								<div
									class="budget-mark"
									style:left={pct(
										row.budget,
										categoryScale,
									)}
								></div>
							{/if}
						</div>
						{#if over}
							<span
								class="status-over"
							>
								⚠ Over budget
								by {peso(
									row.spent -
										(row.budget ??
											0),
								)}
							</span>
						{:else if row.budget != null}
							<span
								class="status-left"
							>
								{peso(
									row.budget -
										row.spent,
								)} left
							</span>
						{/if}
					</li>
				{/each}
			</ul>
			{#if Object.keys(budgets).length}
				<p class="legend">
					<span class="legend-mark"></span> Monthly
					budget
				</p>
			{/if}
		{/if}
	</section>

	<section class="card">
		<h2>Monthly spending</h2>
		<div class="trend" role="list">
			{#each trend as t, i (t.month)}
				<button
					type="button"
					role="listitem"
					class="bar-slot"
					class:selected={t.month ===
						selectedMonth}
					onclick={() => {
						if (
							!monthOptions.includes(
								t.month,
							)
						)
							return;
						selectedMonth = t.month;
					}}
					onmouseenter={() => (hoveredBar = i)}
					onmouseleave={() => (hoveredBar = null)}
					onfocus={() => (hoveredBar = i)}
					onblur={() => (hoveredBar = null)}
					aria-label={`${monthLabel(t.month)}: ${peso(t.spent)} across ${t.count} receipts`}
				>
					{#if hoveredBar === i}
						<span class="tooltip">
							<strong>
								{monthLabel(
									t.month,
								)}
							</strong>
							{peso(t.spent)} · {t.count}
							receipt{t.count === 1
								? ""
								: "s"}
						</span>
					{/if}
					<span class="bar-area">
						{#if t.spent > 0}
							<span
								class="bar"
								style:height={pct(
									t.spent,
									trendMax,
								)}
							>
								{#if t.month === selectedMonth}
									<span
										class="bar-value"
									>
										{peso(
											t.spent,
										)}
									</span>
								{/if}
							</span>
						{/if}
					</span>
					<span class="bar-label">
						{monthLabel(t.month, "short")}
					</span>
				</button>
			{/each}
		</div>
	</section>

	<section class="card">
		<h2>Top stores</h2>
		{#if topStores.length}
			<table>
				<thead>
					<tr>
						<th>Store</th><th class="num">
							Receipts
						</th><th class="num">Spent</th>
					</tr>
				</thead>
				<tbody>
					{#each topStores as s}
						<tr>
							<td>{s.name}</td>
							<td class="num">
								{s.count}
							</td>
							<td class="num">
								{peso(s.spent)}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{:else}
			<p class="empty">
				No receipts for {monthLabel(selectedMonth)}.
				<a href="/">Scan one</a>.
			</p>
		{/if}
	</section>
{/if}

<style>
	.heading {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 1rem;
		margin-bottom: 1rem;
	}
	h1 {
		font-size: 1.4rem;
		margin: 0.5rem 0;
	}
	h2 {
		font-size: 1.05rem;
		margin: 0 0 0.75rem;
	}
	select,
	input {
		padding: 0.5rem;
		border: 1px solid #cbd5e1;
		border-radius: 6px;
		background: white;
		font: inherit;
		color: #0f172a;
	}
	button {
		padding: 0.5rem 0.8rem;
		border: 1px solid #0f766e;
		border-radius: 8px;
		background: white;
		color: #0f766e;
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}
	button:disabled {
		opacity: 0.6;
		cursor: wait;
	}
	button.primary {
		background: #0f766e;
		color: white;
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0 0 0 0);
		white-space: nowrap;
	}
	.notice,
	.error {
		padding: 1rem;
		border-radius: 10px;
		background: white;
		color: #475569;
	}
	.error {
		background: #fef2f2;
		color: #b91c1c;
	}
	.muted {
		color: #94a3b8;
		font-weight: 400;
	}

	.tiles {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 0.75rem;
		margin-bottom: 0.75rem;
	}
	.tile {
		display: grid;
		gap: 0.2rem;
		padding: 0.9rem;
		border-radius: 12px;
		background: white;
	}
	.tile-label {
		color: #64748b;
		font-size: 0.85rem;
	}
	.tile-value {
		font-size: 1.35rem;
		font-variant-numeric: tabular-nums;
	}
	.tile-value.over {
		color: #b91c1c;
	}
	.tile-sub {
		color: #64748b;
		font-size: 0.8rem;
	}

	.card {
		margin-bottom: 0.75rem;
		padding: 1rem;
		border-radius: 12px;
		background: white;
	}
	.card-heading {
		display: flex;
		justify-content: space-between;
		align-items: center;
		margin-bottom: 0.75rem;
	}
	.card-heading h2 {
		margin: 0;
	}
	.empty,
	.hint {
		margin: 0;
		color: #64748b;
	}

	.categories {
		display: grid;
		gap: 0.9rem;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.cat-line {
		display: flex;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 0.3rem;
	}
	.cat-name {
		font-weight: 600;
	}
	.cat-amount {
		font-variant-numeric: tabular-nums;
	}
	.track {
		position: relative;
		height: 10px;
		border-radius: 4px;
		background: #f1f5f9;
	}
	.fill {
		height: 100%;
		border-radius: 4px;
		background: #0f766e;
	}
	.fill.over {
		background: #dc2626;
	}
	.budget-mark,
	.legend-mark {
		width: 2px;
		background: #0f172a;
	}
	.budget-mark {
		position: absolute;
		top: -3px;
		bottom: -3px;
		transform: translateX(-1px);
	}
	.legend {
		display: flex;
		align-items: center;
		gap: 0.4rem;
		margin: 0.9rem 0 0;
		color: #64748b;
		font-size: 0.8rem;
	}
	.legend-mark {
		display: inline-block;
		height: 14px;
	}
	.status-over,
	.status-left {
		display: block;
		margin-top: 0.25rem;
		font-size: 0.8rem;
	}
	.status-over {
		color: #b91c1c;
		font-weight: 600;
	}
	.status-left {
		color: #64748b;
	}

	.budget-form {
		display: grid;
		gap: 0.6rem;
	}
	.budget-form label {
		display: grid;
		grid-template-columns: 1fr minmax(8rem, 12rem);
		align-items: center;
		gap: 0.75rem;
	}
	.form-actions {
		display: flex;
		gap: 0.6rem;
	}

	.trend {
		display: grid;
		grid-template-columns: repeat(6, minmax(0, 1fr));
		gap: 0.5rem;
		height: 11rem;
		padding-top: 1.25rem;
		border-bottom: 1px solid #e2e8f0;
	}
	.bar-slot {
		position: relative;
		display: flex;
		flex-direction: column;
		align-items: center;
		padding: 0;
		border: 0;
		border-radius: 6px;
		background: transparent;
		font-weight: 400;
		cursor: pointer;
	}
	.bar-slot:hover,
	.bar-slot:focus-visible {
		background: #f8fafc;
	}
	.bar-area {
		display: flex;
		flex: 1;
		align-items: flex-end;
		justify-content: center;
		width: 100%;
	}
	.bar {
		width: min(2.25rem, 70%);
		border-radius: 4px 4px 0 0;
		background: #99d5cf;
	}
	.bar {
		position: relative;
	}
	.bar-value {
		position: absolute;
		bottom: calc(100% + 0.25rem);
		left: 50%;
		color: #0f172a;
		font-size: 0.75rem;
		font-weight: 600;
		white-space: nowrap;
		transform: translateX(-50%);
	}
	.bar-slot.selected .bar {
		background: #0f766e;
	}
	.bar-label {
		padding: 0.3rem 0;
		color: #64748b;
		font-size: 0.8rem;
	}
	.bar-slot.selected .bar-label {
		color: #0f172a;
		font-weight: 600;
	}
	.tooltip {
		position: absolute;
		bottom: calc(100% - 1rem);
		left: 50%;
		z-index: 1;
		display: grid;
		padding: 0.4rem 0.6rem;
		border-radius: 6px;
		background: #0f172a;
		color: white;
		font-size: 0.8rem;
		white-space: nowrap;
		transform: translateX(-50%);
		pointer-events: none;
	}

	table {
		width: 100%;
		border-collapse: collapse;
	}
	th,
	td {
		padding: 0.45rem 0;
		border-bottom: 1px solid #e2e8f0;
		text-align: left;
	}
	th {
		color: #64748b;
		font-size: 0.85rem;
		font-weight: 600;
	}
	.num {
		text-align: right;
		font-variant-numeric: tabular-nums;
	}

	@media (max-width: 560px) {
		.tiles {
			grid-template-columns: 1fr;
		}
		.budget-form label {
			grid-template-columns: 1fr;
			gap: 0.3rem;
		}
	}
</style>
