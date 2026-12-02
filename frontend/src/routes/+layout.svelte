<script>
	import { page } from "$app/state";
	let { children } = $props();
	const links = [
		{ href: "/", label: "Scan" },
		{ href: "/receipts", label: "Receipts" },
		{ href: "/dashboard", label: "Dashboard" },
	];
</script>

<header>
	<strong>R.E.S.I.B.O.</strong>
	<nav>
		{#each links as l}
			<a
				href={l.href}
				class:active={page.url.pathname === l.href}
			>
				{l.label}
			</a>
		{/each}
	</nav>
</header>

<main>{@render children()}</main>

<style>
	:global(body) {
		margin: 0;
		font-family: system-ui, sans-serif;
		background: #f5f5f4;
	}
	header {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 0.75rem 1rem;
		background: #0f766e;
		color: white;
		height: 3rem;
		font-size: 1.25rem;
	}
	nav a {
		color: #ccfbf1;
		text-decoration: none;
		margin-left: 0.75rem;
	}
	nav a.active {
		color: white;
		font-weight: 600;
	}
	main {
		max-width: 720px;
		margin: 0 auto;
		padding: 1rem;
	}
</style>
