<script>
	import { onMount } from "svelte";

	const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

	/** @type {{ id: number, created_at: string, store: string | null, date: string | null, total: number | null, category: string | null }[]} */
	let scans = $state([]);
	let loading = $state(true);
	let error = $state("");
	let deletingId = $state(null);
	let deleteError = $state("");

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
	<button type="button" onclick={loadScans} disabled={loading}>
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
					{#if scan.category}<p class="category">{scan.category}</p>{/if}
					<small>Saved {scan.created_at}</small>
				</div>
				<div class="receipt-actions">
					<strong class="total">{peso(scan.total)}</strong>
					<button
						type="button"
						class="delete"
						onclick={() => deleteScan(scan)}
						disabled={deletingId !== null}
						aria-label={`Delete ${scan.store || `receipt ${scan.id}`}`}
					>
						{deletingId === scan.id ? "Deleting..." : "Delete"}
					</button>
				</div>
			</li>
		{/each}
	</ul>
{/if}

{#if deleteError}
	<p class="error" role="alert">{deleteError}</p>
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
	}
</style>