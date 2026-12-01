<script>
	import { onMount } from "svelte";

	const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

	/** @type {{ id: number, created_at: string, store: string | null, date: string | null, total: number | null }[]} */
	let scans = $state([]);
	let loading = $state(true);
	let error = $state("");
	let deletingId = $state(null);
	let deleteError = $state("");
	let editingId = $state(null);
	let loadingEdit = $state(false);
	let savingEdit = $state(false);
	let editForm = $state(null);
	let editError = $state("");

	onMount(() => {
		void loadScans();
	});

	async function loadScans() {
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

	/** @param {{ id: number, store: string | null }} scan */
	async function deleteScan(scan) {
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

	/** @param {{ id: number }} scan */
	async function editScan(scan) {
		editingId = scan.id;
		loadingEdit = true;
		editError = "";
		editForm = null;

		try {
			const response = await fetch(`${API_URL}/scans/${scan.id}`);
			if (!response.ok) {
				throw new Error(`Could not load receipt details (${response.status}).`);
			}

			const record = await response.json();
			editForm = {
				store: record.store ?? "",
				date: record.date ?? "",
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

	function addItem() {
		if (!editForm) return;
		editForm.items = [...editForm.items, { name: "", price: "" }];
	}

	/** @param {number} index */
	function removeItem(index) {
		if (!editForm) return;
		editForm.items = editForm.items.filter((_, itemIndex) => itemIndex !== index);
	}

	/** @param {SubmitEvent} event @param {number} scanId */
	async function saveEdit(event, scanId) {
		event.preventDefault();
		if (!editForm) return;

		const totalValue = String(editForm.total ?? "").trim();
		const total = totalValue === "" ? null : Number(totalValue);
		if (total !== null && !Number.isFinite(total)) {
			editError = "Enter a valid receipt total.";
			return;
		}

		const items = [];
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

		if (total !== null) {
			const itemsTotalCents = items.reduce(
				(sum, item) => sum + Math.round((item.price + Number.EPSILON) * 100),
				0,
			);
			const totalCents = Math.round((total + Number.EPSILON) * 100);
			if (itemsTotalCents !== totalCents) {
				editError = `The items add up to ${peso(itemsTotalCents / 100)}, but the receipt total is ${peso(total)}. Update the items or total before saving.`;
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

			const updated = await response.json();
			scans = scans.map((scan) =>
				scan.id === scanId
					? { ...scan, store: updated.store, date: updated.date, total: updated.total }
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

	function cancelEdit() {
		editingId = null;
		editForm = null;
		editError = "";
	}

	/** @param {number | null} amount */
	function peso(amount) {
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
				<img
					src={`${API_URL}/scans/${scan.id}/image`}
					alt={`Receipt ${scan.id}`}
					loading="lazy"
				/>
				<div class="details">
					<h2>{scan.store || `Receipt #${scan.id}`}</h2>
					<p>{scan.date || "Receipt date not detected"}</p>
					<small>Saved {scan.created_at}</small>
				</div>
				<div class="receipt-actions">
					<strong class="total">{peso(scan.total)}</strong>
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
	.details p {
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
	.receipt img {
		width: 4.5rem;
		height: 5.5rem;
		flex: 0 0 auto;
		border-radius: 6px;
		background: #f1f5f9;
		object-fit: contain;
	}
	.details {
		min-width: 0;
		flex: 1;
	}
	.details h2 {
		overflow: hidden;
		margin: 0 0 0.3rem;
		font-size: 1rem;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.details small {
		display: block;
		margin-top: 0.35rem;
		color: #64748b;
	}
	.receipt-actions {
		display: flex;
		flex: 0 0 auto;
		align-items: center;
		gap: 0.65rem;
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
	.editor input {
		width: 100%;
		box-sizing: border-box;
		padding: 0.55rem;
		border: 1px solid #cbd5e1;
		border-radius: 6px;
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
		.receipt img {
			width: 3.5rem;
			height: 4.5rem;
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