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
	type ReceiptItem = { name: string; price: number };
	type ScanDetail = ScanSummary & {
		items: ReceiptItem[];
		raw_lines: string[];
	};
	type EditableItem = { name: string; price: string | number | null };
	type EditForm = {
		store: string;
		date: string;
		category: string;
		total: string | number | null;
		items: EditableItem[];
	};

	const API_URL: string = env.PUBLIC_API_URL ?? "http://localhost:8000";

	// Category names come from the backend so the two never drift apart
	let CATEGORIES: string[] = $state([]);

	let scans: ScanSummary[] = $state([]);
	let loading: boolean = $state(true);
	let error: string = $state("");
	let deletingId: number | null = $state(null);
	let deleteError: string = $state("");
	let editingId: number | null = $state(null);
	let loadingEdit: boolean = $state(false);
	let savingEdit: boolean = $state(false);
	let editForm: EditForm | null = $state(null);
	let editError: string = $state("");
	let detailId: number | null = $state(null);
	let detailLoadingId: number | null = $state(null);
	let scanDetail: ScanDetail | null = $state(null);
	let detailError: string = $state("");

	onMount(() => {
		void loadScans();
		void loadCategories();
	});

	async function loadCategories(): Promise<void> {
		try {
			const response = await fetch(`${API_URL}/categories`);
			if (response.ok) CATEGORIES = await response.json();
		} catch {
			// The editor still works without the list; loadScans reports connection errors
		}
	}

	async function loadScans(): Promise<void> {
		loading = true;
		error = "";

		try {
			const response = await fetch(`${API_URL}/scans`);
			if (!response.ok) {
				throw new Error(`Could not load receipt history (${response.status}).`);
			}

			scans = await response.json();
		} catch (e) {
			error =
				e instanceof TypeError
					? `Could not reach the server at ${API_URL}. Is the backend running?`
					: e instanceof Error
						? e.message
						: String(e);
		} finally {
			loading = false;
		}
	}

	async function loadDetails(scanId: number): Promise<void> {
		detailLoadingId = scanId;
		detailError = "";
		scanDetail = null;
		try {
			const response = await fetch(`${API_URL}/scans/${scanId}`);
			if (!response.ok) {
				throw new Error(`Could not load receipt details (${response.status}).`);
			}
			const record: ScanDetail = await response.json();
			if (detailId === scanId) scanDetail = record;
		} catch (e) {
			if (detailId === scanId) {
				detailError =
					e instanceof TypeError
						? `Could not reach the server at ${API_URL}. Is the backend running?`
						: e instanceof Error
							? e.message
							: String(e);
			}
		} finally {
			if (detailLoadingId === scanId) detailLoadingId = null;
		}
	}

	async function toggleDetails(scan: ScanSummary): Promise<void> {
		if (detailId === scan.id) {
			detailId = null;
			scanDetail = null;
			detailError = "";
			return;
		}
		detailId = scan.id;
		await loadDetails(scan.id);
	}

	async function deleteScan(scan: ScanSummary): Promise<void> {
		const name = scan.store || `Receipt #${scan.id}`;
		if (
			!window.confirm(
				`Delete ${name}? Its saved image and extracted data will also be permanently deleted.`,
			)
		) {
			return;
		}

		deletingId = scan.id;
		deleteError = "";
		try {
			const response = await fetch(`${API_URL}/scans/${scan.id}`, {
				method: "DELETE",
			});
			if (response.status === 404) {
				throw new Error("This receipt was not found. Refresh the history and try again.");
			}
			if (!response.ok) {
				throw new Error(`Could not delete receipt (${response.status}).`);
			}

			scans = scans.filter((entry) => entry.id !== scan.id);
			if (detailId === scan.id) {
				detailId = null;
				scanDetail = null;
			}
		} catch (e) {
			deleteError =
				e instanceof TypeError
					? `Could not reach the server at ${API_URL}. Is the backend running?`
					: e instanceof Error
						? e.message
						: String(e);
		} finally {
			deletingId = null;
		}
	}

	async function editScan(scan: ScanSummary): Promise<void> {
		editingId = scan.id;
		detailId = null;
		scanDetail = null;
		detailError = "";
		loadingEdit = true;
		editError = "";
		editForm = null;

		try {
			const response = await fetch(`${API_URL}/scans/${scan.id}`);
			if (!response.ok) {
				throw new Error(`Could not load receipt details (${response.status}).`);
			}

			const record: ScanDetail = await response.json();
			editForm = {
				store: record.store ?? "",
				date: record.date ?? "",
				category: record.category ?? "",
				total: record.total == null ? "" : String(record.total),
				items: (record.items ?? []).map((item) => ({
					name: item.name,
					price: String(item.price),
				})),
			};
		} catch (e) {
			editError =
				e instanceof TypeError
					? `Could not reach the server at ${API_URL}. Is the backend running?`
					: e instanceof Error
						? e.message
						: String(e);
			editingId = null;
		} finally {
			loadingEdit = false;
		}
	}

	function addItem(): void {
		if (!editForm) return;
		editForm.items = [...editForm.items, { name: "", price: "" }];
	}

	function removeItem(index: number): void {
		if (!editForm) return;
		editForm.items = editForm.items.filter((_, itemIndex) => itemIndex !== index);
	}

	async function saveEdit(event: SubmitEvent, scanId: number): Promise<void> {
		event.preventDefault();
		if (!editForm) return;

		const totalValue = String(editForm.total ?? "").trim();
		const total = totalValue === "" ? null : Number(totalValue);
		if (total !== null && !Number.isFinite(total)) {
			editError = "Enter a valid receipt total.";
			return;
		}

		const items: ReceiptItem[] = [];
		for (let index = 0; index < editForm.items.length; index += 1) {
			const item = editForm.items[index];
			const name = item.name.trim();
			const priceValue = String(item.price ?? "").trim();
			const price = priceValue === "" ? NaN : Number(priceValue);
			if (!name) {
				editError = `Enter a name for item ${index + 1}.`;
				return;
			}
			if (!Number.isFinite(price)) {
				editError = `Enter a valid price for item ${index + 1}.`;
				return;
			}
			items.push({ name, price });
		}

		// Receipts often have VAT, discounts or skipped lines, so a mismatch is a
		// warning rather than a blocker.
		if (total !== null && items.length > 0) {
			const itemsTotalCents = items.reduce(
				(sum, item) => sum + Math.round((item.price + Number.EPSILON) * 100),
				0,
			);
			const totalCents = Math.round((total + Number.EPSILON) * 100);
			if (
				itemsTotalCents !== totalCents &&
				!window.confirm(
					`The items add up to ${peso(itemsTotalCents / 100)}, but the receipt total is ${peso(total)}. Save anyway?`,
				)
			) {
				return;
			}
		}

		savingEdit = true;
		editError = "";
		try {
			const response = await fetch(`${API_URL}/scans/${scanId}`, {
				method: "PUT",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({
					store: editForm.store.trim() || null,
					date: editForm.date.trim() || null,
					category: editForm.category || null,
					total,
					items,
				}),
			});
			if (response.status === 404) {
				throw new Error("This receipt was not found. Refresh the history and try again.");
			}
			if (!response.ok) {
				throw new Error(`Could not save receipt changes (${response.status}).`);
			}

			const updated: ScanDetail = await response.json();
			scans = scans.map((scan) =>
				scan.id === scanId
					? {
							...scan,
							store: updated.store,
							date: updated.date,
							total: updated.total,
							category: updated.category,
						}
					: scan,
			);
			editingId = null;
			editForm = null;
		} catch (e) {
			editError =
				e instanceof TypeError
					? `Could not reach the server at ${API_URL}. Is the backend running?`
					: e instanceof Error
						? e.message
						: String(e);
		} finally {
			savingEdit = false;
		}
	}

	function cancelEdit(): void {
		editingId = null;
		editForm = null;
		editError = "";
	}

	function peso(amount: number | null): string {
		return amount == null
			? "—"
			: amount.toLocaleString("en-PH", {
					style: "currency",
					currency: "PHP",
				});
	}
</script>

<svelte:head>
	<title>Receipts · RESIBO</title>
</svelte:head>

<section class="heading">
	<div>
		<h1>Receipt history</h1>
		<p>Receipts scanned and saved on this device.</p>
	</div>
	<button
		type="button"
		onclick={loadScans}
		disabled={loading || editingId !== null || deletingId !== null}
	>
		{loading ? "Refreshing..." : "Refresh"}
	</button>
</section>

{#if loading}
	<p class="notice" aria-live="polite">Loading receipt history...</p>
{:else if error}
	<p class="error" role="alert">{error}</p>
{:else if scans.length === 0}
	<p class="notice">No receipts have been scanned yet.</p>
{:else}
	<ul class="receipts">
		{#each scans as scan (scan.id)}
			<li class="receipt">
				<button
					type="button"
					class="receipt-summary"
					onclick={() => toggleDetails(scan)}
					aria-expanded={detailId === scan.id}
					aria-controls={`scan-details-${scan.id}`}
					disabled={editingId !== null || deletingId !== null}
				>
					<img
						src={`${API_URL}/scans/${scan.id}/image`}
						alt=""
						loading="lazy"
					/>
					<div class="summary-text">
						<h2>{scan.store || `Receipt #${scan.id}`}</h2>
						<p>{scan.date || "Receipt date not detected"}</p>
						{#if scan.category}
							<p class="category">{scan.category}</p>
						{/if}
						<small>Saved {scan.created_at}</small>
					</div>
					<strong class="total">{peso(scan.total)}</strong>
					<span class="summary-expander">
						{detailId === scan.id ? "Hide details" : "View details"}
					</span>
				</button>
				<div class="receipt-actions">
					<button
						type="button"
						onclick={() => editScan(scan)}
						disabled={editingId !== null || deletingId !== null}
						aria-label={`Edit ${scan.store || `receipt ${scan.id}`}`}
					>
						Edit
					</button>
					<button
						type="button"
						class="delete"
						onclick={() => deleteScan(scan)}
						disabled={deletingId !== null || editingId !== null}
						aria-label={`Delete ${scan.store || `receipt ${scan.id}`}`}
					>
						{deletingId === scan.id ? "Deleting..." : "Delete"}
					</button>
				</div>
				{#if detailId === scan.id}
					<section id={`scan-details-${scan.id}`} class="full-details">
						{#if detailLoadingId === scan.id}
							<p class="notice">Loading full receipt details...</p>
						{:else if detailError}
							<p class="error" role="alert">{detailError}</p>
							<button type="button" onclick={() => loadDetails(scan.id)}>
								Retry
							</button>
						{:else if scanDetail}
							<div class="detail-overview">
								<img
									class="full-image"
									src={`${API_URL}/scans/${scan.id}/image`}
									alt={`Full image of receipt ${scan.id}`}
								/>
								<dl>
									<dt>Store</dt>
									<dd>{scanDetail.store || "Not detected"}</dd>
									<dt>Receipt date</dt>
									<dd>{scanDetail.date || "Not detected"}</dd>
									<dt>Category</dt>
									<dd>{scanDetail.category || "Not set"}</dd>
									<dt>Total</dt>
									<dd>{peso(scanDetail.total)}</dd>
									<dt>Saved</dt>
									<dd>{scanDetail.created_at}</dd>
								</dl>
							</div>

							<section class="detail-items">
								<h3>Items</h3>
								{#if scanDetail.items?.length}
									<table>
										<thead>
											<tr><th>Item</th><th class="num">Price</th></tr>
										</thead>
										<tbody>
											{#each scanDetail.items as item}
												<tr>
													<td>{item.name}</td>
													<td class="num">{peso(item.price)}</td>
												</tr>
											{/each}
										</tbody>
									</table>
								{:else}
									<p>No line items were detected for this receipt.</p>
								{/if}
							</section>

						{/if}
					</section>
				{/if}
				{#if editingId === scan.id}
					<div class="editor">
						{#if loadingEdit}
							<p>Loading receipt details...</p>
						{:else if editForm}
							<form onsubmit={(event) => saveEdit(event, scan.id)}>
								<label>
									Store
									<input bind:value={editForm.store} maxlength="200" />
								</label>
								<label>
									Receipt date
									<input bind:value={editForm.date} maxlength="100" />
								</label>
								<label>
									Category
									<select bind:value={editForm.category}>
										<option value="">—</option>
										{#if editForm.category && !CATEGORIES.includes(editForm.category)}
											<option value={editForm.category}>{editForm.category}</option>
										{/if}
										{#each CATEGORIES as c}
											<option value={c}>{c}</option>
										{/each}
									</select>
								</label>
								<label>
									Total
									<input bind:value={editForm.total} type="number" step="0.01" />
								</label>

								<div class="items-heading">
									<h3>Items</h3>
									<button type="button" onclick={addItem} disabled={savingEdit}>
										Add item
									</button>
								</div>
								{#each editForm.items as item, index}
									<div class="item-fields">
										<label>
											Item {index + 1}
											<input bind:value={item.name} maxlength="300" />
										</label>
										<label>
											Price
											<input bind:value={item.price} type="number" step="0.01" />
										</label>
										<button
											type="button"
											class="delete"
											onclick={() => removeItem(index)}
											disabled={savingEdit}
											aria-label={`Remove item ${index + 1}`}
										>
											Remove
										</button>
									</div>
								{/each}

								{#if editError}
									<p class="error" role="alert">{editError}</p>
								{/if}
								<div class="form-actions">
									<button type="submit" class="save" disabled={savingEdit}>
										{savingEdit ? "Saving..." : "Save changes"}
									</button>
									<button type="button" onclick={cancelEdit} disabled={savingEdit}>
										Cancel
									</button>
								</div>
							</form>
						{/if}
					</div>
				{/if}
			</li>
		{/each}
	</ul>
{/if}

{#if deleteError}
	<p class="error" role="alert">{deleteError}</p>
{/if}
{#if editError && editingId === null}
	<p class="error" role="alert">{editError}</p>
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
	.heading p,
	.summary-text p {
		margin: 0;
		color: #64748b;
	}
	button {
		padding: 0.55rem 0.8rem;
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
	button.delete {
		border-color: #fecaca;
		color: #b91c1c;
	}
	button.delete:hover:not(:disabled) {
		background: #fef2f2;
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
	.receipts {
		display: grid;
		gap: 0.75rem;
		margin: 0;
		padding: 0;
		list-style: none;
	}
	.receipt {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 1rem;
		padding: 0.75rem;
		border-radius: 12px;
		background: white;
	}
	.receipt-summary {
		display: flex;
		min-width: 0;
		flex: 1 1 28rem;
		align-items: center;
		gap: 1rem;
		padding: 0;
		border: 0;
		background: transparent;
		color: inherit;
		font: inherit;
		font-weight: 400;
		text-align: left;
	}
	.receipt-summary:hover:not(:disabled) {
		background: #f8fafc;
	}
	.receipt-summary:focus-visible {
		outline: 2px solid #0f766e;
		outline-offset: 3px;
	}
	.receipt-summary img {
		width: 4.5rem;
		height: 5.5rem;
		flex: 0 0 auto;
		border-radius: 6px;
		background: #f1f5f9;
		object-fit: contain;
	}
	.summary-text {
		min-width: 0;
		flex: 1;
	}
	.summary-text h2 {
		overflow: hidden;
		margin: 0 0 0.3rem;
		font-size: 1rem;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.summary-text small {
		display: block;
		margin-top: 0.35rem;
		color: #64748b;
	}
	.summary-text .category {
		display: inline-block;
		margin-top: 0.3rem;
		padding: 0.1rem 0.55rem;
		border-radius: 999px;
		background: #f0fdfa;
		color: #0f766e;
		font-size: 0.8rem;
		font-weight: 600;
	}
	.summary-expander {
		color: #0f766e;
		font-size: 0.85rem;
		font-weight: 600;
		white-space: nowrap;
	}
	.receipt-actions {
		display: flex;
		flex: 0 0 auto;
		align-items: center;
		gap: 0.65rem;
	}
	.full-details {
		width: 100%;
		flex: 0 0 100%;
		padding-top: 0.75rem;
		border-top: 1px solid #e2e8f0;
	}
	.detail-overview {
		display: grid;
		grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
		align-items: start;
		gap: 1rem;
	}
	.full-image {
		width: 100%;
		max-height: 24rem;
		border-radius: 8px;
		background: #f1f5f9;
		object-fit: contain;
	}
	.detail-overview dl {
		display: grid;
		grid-template-columns: max-content minmax(0, 1fr);
		gap: 0.45rem 1rem;
		margin: 0;
	}
	.detail-overview dt {
		color: #64748b;
	}
	.detail-overview dd {
		margin: 0;
		overflow-wrap: anywhere;
	}
	.detail-items {
		margin-top: 1rem;
	}
	.detail-items h3 {
		margin: 0 0 0.5rem;
		font-size: 1rem;
	}
	.detail-items table {
		width: 100%;
		border-collapse: collapse;
	}
	.detail-items th,
	.detail-items td {
		padding: 0.45rem 0;
		border-bottom: 1px solid #e2e8f0;
		text-align: left;
	}
	.detail-items .num {
		text-align: right;
	}
	.editor {
		width: 100%;
		padding-top: 0.75rem;
		border-top: 1px solid #e2e8f0;
	}
	.editor form {
		display: grid;
		gap: 0.75rem;
	}
	.editor label {
		display: grid;
		gap: 0.3rem;
		color: #475569;
		font-size: 0.9rem;
	}
	.editor input,
	.editor select {
		width: 100%;
		box-sizing: border-box;
		padding: 0.55rem;
		border: 1px solid #cbd5e1;
		border-radius: 6px;
		background: white;
		font: inherit;
		color: #0f172a;
	}
	.items-heading,
	.form-actions {
		display: flex;
		align-items: center;
		gap: 0.6rem;
	}
	.items-heading {
		justify-content: space-between;
	}
	.items-heading h3 {
		margin: 0;
		font-size: 1rem;
	}
	.item-fields {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(6rem, 0.5fr) auto;
		align-items: end;
		gap: 0.6rem;
	}
	button.save {
		background: #0f766e;
		color: white;
	}
	.total {
		white-space: nowrap;
	}
	@media (max-width: 480px) {
		.receipt {
			gap: 0.65rem;
		}
		.receipt-summary {
			flex-basis: 100%;
			gap: 0.65rem;
		}
		.receipt-summary img {
			width: 3.5rem;
			height: 4.5rem;
		}
		.summary-expander {
			font-size: 0.75rem;
		}
		.detail-overview {
			grid-template-columns: 1fr;
		}
		.total {
			font-size: 0.9rem;
		}
		.item-fields {
			grid-template-columns: minmax(0, 1fr) minmax(5rem, 0.6fr);
		}
		.item-fields button {
			grid-column: 2;
			justify-self: end;
		}
	}
</style>