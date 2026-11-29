/**
 * @jest-environment node
 */
// Contract test (Frontend Guide §12): every backend API fixture fits both the JSON Schema and the TypeScript
// type generated from it; the copies in mocks/ and the generated types are current.
import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import path from 'node:path';
import ts from 'typescript';

import fixtureContracts from '@mocks/fixture-contracts.json';

const ROOT = path.resolve(__dirname, '..');
const CONTRACTS = path.resolve(ROOT, '../contracts/agents');
const BACKEND = path.resolve(ROOT, '../tests/fixtures');
const COPIES = path.resolve(ROOT, 'mocks/fixtures');

const read = (file: string) => readFileSync(file, 'utf8').replace(/\r\n/g, '\n');
const entries = Object.entries(fixtureContracts);

// Fixtures that are not API objects: agent-to-agent messages and test data.
const NOT_API = [
  'city_samples.json',
  'conversation_input.json',
  'decision_output.json',
  'language_eval.json',
  'last_mile_output.json',
  'live_events.json',
  'monitoring_output.json',
  'next_bus.json',
  'route_planner_input.json',
];

/** Type-check each source as its own module against the real compiler; returns the error messages. */
function typeErrors(sources: Map<string, string>): string[] {
  const options: ts.CompilerOptions = {
    strict: true,
    noEmit: true,
    skipLibCheck: true,
    types: [],
    target: ts.ScriptTarget.ES2022,
    module: ts.ModuleKind.ESNext,
    moduleResolution: ts.ModuleResolutionKind.Bundler,
  };
  const host = ts.createCompilerHost(options);
  const virtual = new Map([...sources].map(([name, text]) => [path.join(ROOT, name).replace(/\\/g, '/'), text]));
  const { fileExists, readFile, getSourceFile } = host;
  host.fileExists = (file) => virtual.has(file) || fileExists(file);
  host.readFile = (file) => virtual.get(file) ?? readFile(file);
  host.getSourceFile = (file, language, ...rest) => {
    const text = virtual.get(file);
    return text === undefined
      ? getSourceFile(file, language, ...rest)
      : ts.createSourceFile(file, text, language, true);
  };
  const program = ts.createProgram([...virtual.keys()], options, host);
  return ts
    .getPreEmitDiagnostics(program)
    .map(
      (d) =>
        `${path.basename(d.file?.fileName ?? '')}: ${ts.flattenDiagnosticMessageText(d.messageText, ' ')}`,
    );
}

const typeName = (contract: string): string => {
  const index = read(path.join(ROOT, 'src/types/generated/index.ts'));
  const match = new RegExp(`export type \\{ (\\w+) \\} from './${contract}';`).exec(index);
  if (!match) throw new Error(`No generated type for ${contract}`);
  return match[1]!;
};

const assignment = (contract: string, json: string) =>
  `import type { ${typeName(contract)} } from './src/types/generated/${contract}';\n` +
  `const value: ${typeName(contract)} = ${json};\nexport default value;\n`;

describe('fixtures', () => {
  it('lists every backend API fixture', () => {
    const backend = readdirSync(BACKEND).filter((f) => f.endsWith('.json') && !NOT_API.includes(f));
    expect(Object.keys(fixtureContracts).sort()).toEqual(backend.sort());
  });

  it.each(entries)('%s in mocks/ equals the backend file (npm run fixtures)', (file) => {
    expect(read(path.join(COPIES, file))).toBe(read(path.join(BACKEND, file)));
  });

  it.each(entries)('%s satisfies contracts/agents/%s.json', (file, contract) => {
    const ajv = new Ajv2020({ strict: false, allErrors: true });
    addFormats(ajv);
    const validate = ajv.compile(JSON.parse(read(path.join(CONTRACTS, `${contract}.json`))));
    validate(JSON.parse(read(path.join(COPIES, file))));
    expect(validate.errors ?? []).toEqual([]);
  });

  it('every fixture parses against its generated TypeScript type', () => {
    const sources = new Map(
      entries.map(([file, contract]) => [
        `__fixture_${file.replace('.json', '')}.ts`,
        assignment(contract, read(path.join(COPIES, file))),
      ]),
    );
    expect(typeErrors(sources)).toEqual([]);
  });

  it('the type check does catch a wrong fixture', () => {
    const wrong = JSON.parse(read(path.join(COPIES, 'demo_final_response.json')));
    wrong.status = 'maybe';
    const errors = typeErrors(new Map([['__wrong.ts', assignment('final_response', JSON.stringify(wrong))]]));
    expect(errors.join('\n')).toContain('maybe');
  });
});

describe('generated types', () => {
  it('cover every contract', () => {
    for (const file of readdirSync(CONTRACTS).filter((f) => f.endsWith('.json'))) {
      expect(existsSync(path.join(ROOT, 'src/types/generated', file.replace('.json', '.ts')))).toBe(true);
    }
  });

  it('are current with contracts/agents (npm run types)', () => {
    const run = () =>
      execFileSync(process.execPath, ['scripts/generate-types.js', '--check'], {
        cwd: ROOT,
        encoding: 'utf8',
        stdio: 'pipe',
      });
    expect(run).not.toThrow();
  });
});
