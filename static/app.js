const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

const MOODS = {
  mystery: "Mystery",
  upbeat: "Upbeat",
  dramatic: "Dramatic",
  calm: "Calm",
  tense: "Tense",
};

const EXEMPLO = {
  titulo: "The last cheese bread",
  historia: `At Mr. Jorge's bakery, one cheese bread vanished every day.
Always the last one.
He swore it was the wind.
But the crumbs pointed backwards, not forwards.
And there was flour on the counter at seven forty.
In the ledger, one line a day: internal consumption.
I decided to catch the thief.
Seven thirty-eight: Mr. Jorge in his slippers takes the last bread.
He saw me, grabbed his coffee and wrote: internal consumption.`,
};

const estado = { voz: "female", mood: "mystery", resolucao: 720, job: null, audio: null, tocando: null, modeloPronto: false };
const estadoModelos = { itens: [], atual: null, kokoro: false, timer: null };
const ORDEM = ["narracao", "storyboard", "render", "final"];
const TITULOS = {
  narracao: "Giving voice to the story",
  storyboard: "Directing the shots",
  render: "Drawing the frames",
  final: "Finishing the video",
};

const conexao = $("#conexao");
const conexaoTexto = $("#conexao-texto");
const aviso = $("#aviso");
const palco = $("#palco");
const progresso = $("#progresso");
const resultado = $("#resultado");
const log = $("#log");
const barra = $("#barra-fill");
const percentual = $("#percentual");
const etapas = $("#etapas");
const progressoTitulo = $("#progresso-titulo");

function toast(mensagem) {
  const el = $("#toast");
  el.textContent = mensagem;
  el.classList.add("mostra");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("mostra"), 4200);
}

const ABBR = /\b(Mr|Mrs|Ms|Dr|Dra|St|vs|Jr|Sr|Sra|Srta|Prof|Profa|U\.S|e\.g|i\.e|No|Inc|Co|Mt|Ltda|Av|n|nº|p|pág|etc)\.$/i;

function frases(texto) {
  const saida = [];
  for (const paragrafo of texto.replace(/\r/g, "").split(/\n/)) {
    const limpo = paragrafo.trim();
    if (!limpo || limpo.startsWith("#")) continue;
    const partes = limpo
      .split(/(?<=[.!?…])["”’)\]]*\s+/)
      .map((s) => s.trim())
      .filter(Boolean);
    const juntas = [];
    for (const parte of partes) {
      if (juntas.length && ABBR.test(juntas[juntas.length - 1])) {
        juntas[juntas.length - 1] += " " + parte;
      } else {
        juntas.push(parte);
      }
    }
    saida.push(...juntas);
  }
  return saida;
}

function duracao(segundos) {
  const s = Math.max(0, Math.round(segundos));
  if (s < 60) return `${s} s`;
  return `${Math.floor(s / 60)} min ${s % 60} s`;
}

function atualizarContagem() {
  const lista = frases($("#historia").value);
  const palavras = lista.join(" ").split(/\s+/).filter(Boolean).length;
  $("#contagem").textContent = `${lista.length} ${lista.length === 1 ? "sentence" : "sentences"}`;
  $("#estimativa").textContent = `≈ ${duracao(palavras * 0.4 + lista.length * 0.3)}`;
}

function salvar() {
  try {
    localStorage.setItem("fable", JSON.stringify({
      titulo: $("#titulo").value,
      historia: $("#historia").value,
      voz: estado.voz,
      mood: estado.mood,
      resolucao: estado.resolucao,
    }));
  } catch { /* no storage */ }
}

function restaurar() {
  try {
    const salvo = JSON.parse(localStorage.getItem("fable") || "null");
    if (!salvo) return;
    $("#titulo").value = salvo.titulo || "";
    $("#historia").value = salvo.historia || "";
    if (salvo.voz) estado.voz = salvo.voz;
    if (salvo.mood) estado.mood = salvo.mood;
    if (salvo.resolucao) estado.resolucao = salvo.resolucao;
  } catch { /* ignore */ }
}

function renderVozes(vozes) {
  const lista = vozes || [
    { id: "female", nome: "Heart", rotulo: "Female" },
    { id: "male", nome: "Michael", rotulo: "Male" },
  ];
  $("#vozes").innerHTML = "";
  for (const v of lista) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "voz" + (v.id === estado.voz ? " ativo" : "");
    botao.dataset.voz = v.id;
    botao.innerHTML = `
      <span class="avatar ${v.id}">${v.nome[0]}</span>
      <span class="voz-nome">${v.rotulo}</span>
      <span class="voz-sub">${v.nome} · en-US</span>
      <span class="ouvir" role="button" tabindex="0" aria-label="Hear the ${v.rotulo} voice">
        <span class="icone-play" aria-hidden="true">▶</span>
        <span class="barras" aria-hidden="true"><i></i><i></i><i></i></span>
      </span>`;
    botao.addEventListener("click", () => {
      estado.voz = v.id;
      $$(".voz").forEach((b) => b.classList.toggle("ativo", b.dataset.voz === v.id));
      salvar();
    });
    const ouvir = $(".ouvir", botao);
    const tocar = (evento) => {
      evento.stopPropagation();
      ouvirVoz(v.id, ouvir);
    };
    ouvir.addEventListener("click", tocar);
    ouvir.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") tocar(e);
    });
    $("#vozes").appendChild(botao);
  }
}

async function ouvirVoz(voz, botao) {
  if (estado.audio) {
    estado.audio.pause();
    estado.audio = null;
  }
  if (estado.tocando) estado.tocando.classList.remove("tocando");
  if (estado.tocando === botao) {
    estado.tocando = null;
    return;
  }
  botao.classList.add("tocando");
  estado.tocando = botao;
  try {
    const resposta = await fetch(`/api/voz/${voz}`);
    if (!resposta.ok) throw new Error("preview unavailable");
    const url = URL.createObjectURL(await resposta.blob());
    const audio = new Audio(url);
    estado.audio = audio;
    const fim = () => {
      botao.classList.remove("tocando");
      estado.tocando = null;
      URL.revokeObjectURL(url);
    };
    audio.addEventListener("ended", fim);
    audio.addEventListener("error", fim);
    await audio.play();
  } catch {
    botao.classList.remove("tocando");
    estado.tocando = null;
    toast("Couldn't load the voice preview.");
  }
}

function renderMoods(moods) {
  const lista = moods || Object.keys(MOODS);
  $("#moods").innerHTML = "";
  for (const id of lista) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "mood" + (id === estado.mood ? " ativo" : "");
    botao.innerHTML = `<span class="mood-ponto" aria-hidden="true"></span>${MOODS[id] || id}`;
    botao.dataset.mood = id;
    botao.addEventListener("click", () => {
      estado.mood = id;
      $$(".mood").forEach((b) => b.classList.toggle("ativo", b.dataset.mood === id));
      salvar();
    });
    $("#moods").appendChild(botao);
  }
}

/* ---------- models ---------- */

function renderKokoro() {
  const el = $("#kokoro-status");
  el.innerHTML = "";
  const ponto = document.createElement("span");
  ponto.className = "kokoro-ponto" + (estadoModelos.kokoro ? " ok" : "");
  const texto = document.createElement("span");
  texto.textContent = estadoModelos.kokoro ? "Voices ready · Kokoro" : "Voices not downloaded";
  el.append(ponto, texto);
  if (!estadoModelos.kokoro) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "link";
    botao.textContent = "Download 340 MB";
    botao.addEventListener("click", baixarVozes);
    el.appendChild(botao);
  }
}

function renderDescarga(d) {
  const caixa = $("#descarga");
  if (!d || !d.ativo) {
    caixa.classList.add("escondido");
    return;
  }
  caixa.classList.remove("escondido");
  const modelo = estadoModelos.itens.find((m) => m.id === d.id);
  $("#descarga-texto").textContent =
    d.mensagem || (d.tipo === "kokoro" ? "Downloading the voices…" : `Downloading ${modelo ? modelo.nome : "the model"}…`);
  const pct = Math.max(0, Math.min(100, Number(d.pct) || 0));
  $("#descarga-pct").textContent = `${Math.round(pct)}%`;
  $("#descarga-barra").style.width = `${pct}%`;
}

function renderModelos(dados) {
  estadoModelos.itens = dados.itens || [];
  estadoModelos.atual = dados.atual || null;
  estadoModelos.kokoro = !!dados.kokoro;
  const box = $("#modelos");
  box.innerHTML = "";
  const baixando = dados.download && dados.download.ativo ? dados.download.id : null;
  for (const m of estadoModelos.itens) {
    const pronto = !!m.instalado;
    const ativo = !!dados.atual && dados.atual.id === m.id;
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "modelo-opcao" + (ativo ? " ativo" : "") + (pronto ? " pronto" : "") +
      (baixando === m.id ? " baixando" : "");
    botao.dataset.id = m.id;
    const acao = baixando === m.id ? "Downloading" : ativo ? "Active" : pronto ? "Use" : "Download";
    botao.innerHTML = `
      <span class="modelo-radio" aria-hidden="true"></span>
      <span class="modelo-info">
        <span class="modelo-nome"></span>
        <span class="modelo-meta"></span>
      </span>
      <span class="modelo-acao"></span>`;
    $(".modelo-nome", botao).textContent = m.nome;
    const nivel = document.createElement("span");
    nivel.className = "modelo-nivel";
    nivel.textContent = m.nivel;
    $(".modelo-nome", botao).appendChild(nivel);
    $(".modelo-meta", botao).textContent = `${m.ram} RAM · ${m.tamanho}`;
    $(".modelo-acao", botao).textContent = acao;
    botao.title = m.nota;
    botao.addEventListener("click", () => {
      if (!pronto) return iniciarDescarga(m.id);
      if (!ativo) return escolherModelo(m.id);
    });
    box.appendChild(botao);
  }
  const caminho = dados.atual && dados.atual.custom ? dados.atual.caminho || "" : "";
  $("#modelo-caminho").textContent = caminho;
  $("#modelo-caminho").title = caminho;
  renderKokoro();
  renderDescarga(dados.download);
}

async function carregarModelos() {
  try {
    const resposta = await fetch("/api/models");
    if (!resposta.ok) return;
    renderModelos(await resposta.json());
  } catch { /* the config poll will retry */ }
}

async function escolherModelo(id) {
  try {
    const resposta = await fetch("/api/models/select", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.detail || "Couldn't select that model.");
    renderModelos(dados.config);
    await carregarConfig();
    toast(`${dados.atual.nome} selected.`);
  } catch (erro) {
    toast(erro.message);
  }
}

function acompanharDescarga() {
  clearInterval(estadoModelos.timer);
  estadoModelos.timer = setInterval(async () => {
    try {
      const resposta = await fetch("/api/models/status");
      const dados = await resposta.json();
      renderDescarga(dados.download);
      if (!dados.download.ativo) {
        clearInterval(estadoModelos.timer);
        estadoModelos.timer = null;
        if (dados.download.erro) toast(`Download failed: ${dados.download.erro}`);
        else if (dados.download.concluido) toast(dados.download.mensagem || "Download complete.");
        await carregarModelos();
        await carregarConfig();
      }
    } catch { /* keep polling while the server writes files */ }
  }, 900);
}

async function iniciarDescarga(id) {
  try {
    const resposta = await fetch("/api/models/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.detail || "Couldn't start the download.");
    const modelo = estadoModelos.itens.find((m) => m.id === id);
    toast(`${modelo ? modelo.nome : "Model"} download started.`);
    renderDescarga(dados.status);
    acompanharDescarga();
  } catch (erro) {
    toast(erro.message);
  }
}

async function baixarVozes() {
  try {
    const resposta = await fetch("/api/models/voices", { method: "POST" });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.detail || "Couldn't start the voice download.");
    toast("Downloading the Kokoro voices.");
    renderDescarga(dados.status);
    acompanharDescarga();
  } catch (erro) {
    toast(erro.message);
  }
}

async function escolherPasta() {
  const botao = $("#modelo-pasta");
  const original = botao.textContent;
  botao.disabled = true;
  botao.textContent = "Choose a folder…";
  try {
    const resposta = await fetch("/api/models/locate", { method: "POST" });
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.detail || "Couldn't open the folder picker.");
    if (dados.cancelado) return;
    renderModelos(dados.config);
    await carregarConfig();
    toast(`${dados.atual.nome} selected.`);
  } catch (erro) {
    toast(erro.message);
  } finally {
    botao.disabled = false;
    botao.textContent = original;
  }
}

function renderResolucao() {
  $$("#resolucao button").forEach((b) => {
    b.classList.toggle("ativo", Number(b.dataset.res) === estado.resolucao);
  });
}

function ligarResolucao() {
  $$("#resolucao button").forEach((b) => {
    b.addEventListener("click", () => {
      estado.resolucao = Number(b.dataset.res);
      renderResolucao();
      salvar();
    });
  });
}

function logLinha(texto, classe = "") {
  const perto = log.scrollTop + log.clientHeight >= log.scrollHeight - 30;
  const linha = document.createElement("div");
  if (classe) linha.className = classe;
  linha.textContent = texto;
  log.appendChild(linha);
  while (log.children.length > 600) log.removeChild(log.firstChild);
  if (perto) log.scrollTop = log.scrollHeight;
}

function limparProgresso() {
  log.innerHTML = "";
  barra.style.width = "0%";
  percentual.textContent = "0%";
  progressoTitulo.textContent = "Preparing…";
  $$(".etapa").forEach((e) => e.classList.remove("atual", "feita"));
}

function mostrarTela(tela) {
  palco.classList.toggle("escondido", tela !== "palco");
  progresso.classList.toggle("escondido", tela !== "progresso");
  resultado.classList.toggle("escondido", tela !== "resultado");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function atualizarProgresso(evento) {
  const indice = ORDEM.indexOf(evento.etapa);
  if (indice >= 0) {
    $$(".etapa").forEach((el, i) => {
      el.classList.toggle("feita", i < indice);
      el.classList.toggle("atual", i === indice);
    });
    progressoTitulo.textContent = TITULOS[evento.etapa] || "Generating…";
  }
  if (typeof evento.pct === "number") {
    barra.style.width = `${Math.min(100, evento.pct)}%`;
    percentual.textContent = `${Math.round(evento.pct)}%`;
  }
  if (evento.mensagem) logLinha(evento.mensagem, evento.pct == null ? "" : "forte");
}

async function gerar() {
  const titulo = $("#titulo").value.trim();
  const historia = $("#historia").value;
  const lista = frases(historia);
  if (!titulo) return toast("Give the story a title.");
  if (lista.length < 4) return toast("Write at least 4 sentences.");
  if (lista.length > 80) return toast("The story has too many sentences. Use up to 80.");
  if (!estadoModelos.kokoro) {
    $(".modelo-cartao").scrollIntoView({ behavior: "smooth", block: "center" });
    return toast("Download the voices in the model panel first.");
  }
  if (!estado.modeloPronto) {
    $(".modelo-cartao").scrollIntoView({ behavior: "smooth", block: "center" });
    return toast(aviso.textContent || "Download or pick a model first.");
  }

  salvar();
  limparProgresso();
  mostrarTela("progresso");
  logLinha("Sending the story to the studio…", "forte");

  let resposta;
  try {
    resposta = await fetch("/api/gerar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        titulo,
        historia,
        voz: estado.voz,
        mood: estado.mood,
        resolucao: estado.resolucao,
        jobs: 2,
      }),
    });
  } catch {
    return falhar("Couldn't reach the local server.");
  }
  if (!resposta.ok) {
    const erro = await resposta.json().catch(() => ({}));
    return falhar(erro.detail || "Couldn't start the generation.");
  }

  const { id } = await resposta.json();
  estado.job = id;
  const fonte = new EventSource(`/api/jobs/${id}/events`);
  fonte.onmessage = (mensagem) => {
    const dado = JSON.parse(mensagem.data);
    if (dado.type === "progress") atualizarProgresso(dado);
    else if (dado.type === "done") {
      fonte.close();
      concluir(dado.resultado, id);
    } else if (dado.type === "error") {
      fonte.close();
      falhar(dado.mensagem);
    }
  };
  fonte.onerror = () => {
    if (estado.job) logLinha("Lost the server connection; retrying…", "erro");
  };
}

function falhar(mensagem) {
  logLinha(mensagem, "erro");
  progressoTitulo.textContent = "Something went wrong";
  barra.style.width = "0%";
  percentual.textContent = "—";
  toast(mensagem);
}

function concluir(dados, jobId) {
  estado.job = null;
  $$(".etapa").forEach((e) => {
    e.classList.remove("atual");
    e.classList.add("feita");
  });
  barra.style.width = "100%";
  percentual.textContent = "100%";
  setTimeout(() => {
    mostrarTela("resultado");
    const player = $("#player");
    player.src = `${dados.url}?v=${Date.now()}`;
    $("#resultado-titulo").textContent = dados.titulo;
    $("#resultado-meta").textContent =
      `${duracao(dados.duracao)} · ${estado.resolucao}p · ${dados.planos} shots · ${dados.voz} voice`;
    $("#baixar").href = dados.url;
    $("#baixar").download = "video.mp4";
    $("#revelar").onclick = () => fetch(`/api/revelar/${jobId}`, { method: "POST" });
    player.play().catch(() => {});
  }, 500);
}

function voltarAoEditor() {
  estado.job = null;
  const player = $("#player");
  player.pause();
  player.removeAttribute("src");
  player.load();
  mostrarTela("palco");
  $("#historia").focus();
}

function nomeCurto(modelo) {
  const base = (modelo || "").split("/").pop();
  const curto = base
    .replace(/-MLX(?:[-_].*)?$/i, "")
    .replace(/-(?:Instruct|Chat)(?:[-_].*)?$/i, "")
    .replace(/-(?:\d+)bit$/i, "")
    .replace(/-Uncensored(?:[-_].*)?$/i, "")
    .replace(/^(Qwen[\d.]+)[-_]/i, "$1 ");
  return curto || "model";
}

async function carregarConfig() {
  try {
    const resposta = await fetch("/api/config");
    const dados = await resposta.json();
    const nome = dados.backend === "mlx" ? "MLX" : dados.backend === "ollama" ? "Ollama" : "Model server";
    const curto = nomeCurto(dados.modelo_nome || dados.modelo);
    estado.modeloPronto = !!dados.pronto;
    conexao.className = `conexao ${dados.pronto ? "ok" : "ruim"}`;
    conexaoTexto.textContent = dados.pronto ? `${nome} · ${curto}` : `${nome} · setup needed`;
    conexao.title = `${dados.modelo_nome || dados.modelo} · ${dados.modelo_caminho || dados.servidor || ""}`;
    aviso.textContent = dados.pronto ? "" : dados.dica;
    estadoModelos.kokoro = !!dados.kokoro;
    renderKokoro();
    renderVozes(dados.vozes);
    renderMoods(dados.moods);
  } catch {
    conexao.className = "conexao ruim";
    conexaoTexto.textContent = "local server offline";
    aviso.textContent = "Start the studio again from the Fable app.";
  }
}

$("#historia").addEventListener("input", () => {
  atualizarContagem();
  salvar();
});
$("#titulo").addEventListener("input", salvar);

$("#exemplo").addEventListener("click", () => {
  $("#titulo").value = EXEMPLO.titulo;
  $("#historia").value = EXEMPLO.historia;
  atualizarContagem();
  salvar();
});

$("#limpar").addEventListener("click", () => {
  $("#historia").value = "";
  atualizarContagem();
  salvar();
  $("#historia").focus();
});

$("#gerar").addEventListener("click", gerar);
$("#voltar-editor").addEventListener("click", voltarAoEditor);
$("#novo").addEventListener("click", voltarAoEditor);
$("#modelo-pasta").addEventListener("click", escolherPasta);

$("#comecar").addEventListener("click", () => {
  const editor = document.querySelector(".editor");
  editor.scrollIntoView({ behavior: "smooth", block: "center" });
  setTimeout(() => $("#titulo").focus({ preventScroll: true }), 450);
});

document.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
    e.preventDefault();
    if (!palco.classList.contains("escondido")) gerar();
  }
});

restaurar();
renderVozes();
renderMoods();
renderResolucao();
ligarResolucao();
atualizarContagem();
carregarModelos();
carregarConfig();
