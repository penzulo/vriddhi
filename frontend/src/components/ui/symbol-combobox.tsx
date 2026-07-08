import { ChevronsUpDown } from "lucide-react";
import { useState } from "react";
import { Button } from "#/components/ui/button.tsx";
import {
	Command,
	CommandEmpty,
	CommandGroup,
	CommandInput,
	CommandItem,
	CommandList,
} from "#/components/ui/command.tsx";
import {
	Popover,
	PopoverContent,
	PopoverTrigger,
} from "#/components/ui/popover.tsx";

interface SymbolComboboxProps {
	symbols: string[];
	value: string | undefined;
	onValueChange: (symbol: string | undefined) => void;
	placeholder?: string;
}

export function SymbolCombobox({
	symbols,
	value,
	onValueChange,
	placeholder = "Select symbol…",
}: SymbolComboboxProps) {
	const [open, setOpen] = useState(false);

	return (
		<Popover open={open} onOpenChange={setOpen}>
			<PopoverTrigger asChild>
				<Button
					variant="outline"
					role="combobox"
					aria-expanded={open}
					className="w-44 justify-between font-mono text-xs"
				>
					{value ?? (
						<span className="text-muted-foreground">{placeholder}</span>
					)}
					<ChevronsUpDown className="size-3 shrink-0 opacity-50" />
				</Button>
			</PopoverTrigger>
			<PopoverContent className="w-44 p-0">
				<Command>
					<CommandInput placeholder="Search symbols…" className="text-xs" />
					<CommandList>
						<CommandEmpty>No symbol found.</CommandEmpty>
						<CommandGroup>
							{symbols.map((s) => (
								<CommandItem
									key={s}
									value={s}
									onSelect={(currentValue) => {
										onValueChange(
											currentValue === value ? undefined : currentValue,
										);
										setOpen(false);
									}}
									className="font-mono text-xs"
								>
									{s}
								</CommandItem>
							))}
						</CommandGroup>
					</CommandList>
				</Command>
			</PopoverContent>
		</Popover>
	);
}
