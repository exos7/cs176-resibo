<script>
	import { env } from "$env/dynamic/public";

	const API_URL = env.PUBLIC_API_URL ?? "http://localhost:8000";

	/** @type {File | null} */
	let file = $state(null);
	let previewUrl = $state("");
	let dragging = $state(false);
	let loading = $state(false);
	let error = $state("");
	/** @type {{ id?: number, store?: string, date?: string, total?: number, category?: string, items?: { name: string, price: number }[] } | null} */
	let result = $state(null);

	/** @type {HTMLInputElement} */
	let input;

	/** @param {File | undefined | null} f */
	function setFile(f) {
		if (!f) return;
		if (!f.type.startsWith("image/")) {
			error = "Please choose an image file.";
			return;
		}
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		file = f;
		previewUrl = URL.createObjectURL(f);
		error = "";
		result = null;
	}

	function reset() {
		if (previewUrl) URL.revokeObjectURL(previewUrl);
		file = null;
		previewUrl = "";
		error = "";
		result = null;
		if (input) input.value = "";
	}

	async function scan() {
		if (!file) return;
		loading = true;
		error = "";
		result = null;
		try {
			const body = new FormData();
			body.append("file", file);
			const res = await fetch(`${API_URL}/scan`, {
				method: "POST",
				body,
			});
			if (!res.ok)
				throw new Error(
					`Server responded with ${res.status}`,
				);
			result = await res.json();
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

	/** @param {number | undefined} n */
	const peso = (n) =>
		n == null
			? "—"
			: n.toLocaleString("en-PH", {
					style: "currency",
					currency: "PHP",
				});
</script>

<svelte:head>
	<title>Scan · RESIBO</title>
</svelte:head>

<h1>Scan a receipt</h1>

{#if !file}
	<button
		type="button"
		class="dropzone"
		class:dragging
		onclick={() => input.click()}
		ondragover={(e) => {
			e.preventDefault();
			dragging = true;
		}}
		ondragleave={() => (dragging = false)}
		ondrop={(e) => {
			e.preventDefault();
			dragging = false;
			setFile(e.dataTransfer?.files[0]);
		}}
	>
		<span class="icon" aria-hidden="true">📷</span>
		<strong>Take a photo or choose an image</strong>
		<span class="hint">or drag and drop it here</span>
	</button>
{:else}
	<div class="preview">
		<img src={previewUrl} alt="Selected receipt" />
	</div>
	<div class="actions">
		<button
			type="button"
			class="secondary"
			onclick={reset}
			disabled={loading}
		>
			Choose another
		</button>
		<button
			type="button"
			class="primary"
			onclick={scan}
			disabled={loading}
		>
			{loading ? "Scanning…" : "Scan receipt"}
		</button>
	</div>
{/if}

<input
	bind:this={input}
	type="file"
	accept="image/*"
	capture="environment"
	hidden
	onchange={(e) => setFile(e.currentTarget.files?.[0])}
/>

{#if error}
	<p class="error" role="alert">{error}</p>
{/if}

{#if result}
	<section class="result">
		<h2>Extracted details</h2>
		<dl>
			<dt>Store</dt>
			<dd>{result.store ?? "—"}</dd>
			<dt>Date</dt>
			<dd>{result.date ?? "—"}</dd>
			<dt>Category</dt>
			<dd>{result.category ?? "—"}</dd>
			<dt>Total</dt>
			<dd class="total">{peso(result.total)}</dd>
		</dl>

		{#if result.items?.length}
			<table>
				<thead>
					<tr>
						<th>Item</th><th class="num">
							Price
						</th>
					</tr>
				</thead>
				<tbody>
					{#each result.items as item}
						<tr>
							<td>{item.name}</td><td
								class="num"
							>
								{peso(
									item.price,
								)}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		{/if}

		{#if result.id}
			<p class="saved">
				Saved. <a href="/receipts">View it in receipt history</a> to edit the details.
			</p>
		{/if}
	</section>
{/if}

<style>
	h1 {
		font-size: 1.4rem;
		margin: 0.5rem 0 1rem;
	}
	.dropzone {
		width: 100%;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 0.35rem;
		padding: 3rem 1rem;
		border: 2px dashed #94a3b8;
		border-radius: 12px;
		background: white;
		color: #334155;
		font: inherit;
		cursor: pointer;
	}
	.dropzone:hover,
	.dropzone.dragging {
		border-color: #0f766e;
		background: #f0fdfa;
	}
	.icon {
		font-size: 2.5rem;
	}
	.hint {
		font-size: 0.9rem;
		color: #64748b;
	}
	.preview {
		background: white;
		border-radius: 12px;
		padding: 0.5rem;
		text-align: center;
	}
	.preview img {
		max-width: 100%;
		max-height: 60vh;
		border-radius: 8px;
	}
	.actions {
		display: flex;
		gap: 0.5rem;
		margin-top: 0.75rem;
	}
	.actions button {
		flex: 1;
		padding: 0.75rem;
		border-radius: 8px;
		font: inherit;
		font-weight: 600;
		cursor: pointer;
	}
	.actions button:disabled {
		opacity: 0.6;
		cursor: wait;
	}
	.primary {
		background: #0f766e;
		color: white;
		border: none;
	}
	.secondary {
		background: white;
		color: #0f766e;
		border: 1px solid #0f766e;
	}
	.error {
		margin-top: 0.75rem;
		padding: 0.75rem;
		border-radius: 8px;
		background: #fef2f2;
		color: #b91c1c;
	}
	.result {
		margin-top: 1rem;
		padding: 1rem;
		background: white;
		border-radius: 12px;
	}
	.result h2 {
		font-size: 1.1rem;
		margin: 0 0 0.75rem;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 0.4rem 1rem;
		margin: 0 0 1rem;
	}
	dt {
		color: #64748b;
	}
	dd {
		margin: 0;
	}
	.total {
		font-weight: 700;
	}
	table {
		width: 100%;
		border-collapse: collapse;
	}
	th,
	td {
		padding: 0.4rem 0;
		border-bottom: 1px solid #e2e8f0;
		text-align: left;
	}
	.num {
		text-align: right;
	}
	.saved {
		margin: 1rem 0 0;
		color: #0f766e;
		font-weight: 600;
	}
</style>