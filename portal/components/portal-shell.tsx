"use client";

import type { CSSProperties, ReactNode } from "react";
import { Activity, ChevronsUpDown, GraduationCap, House, LayoutGrid, LogOut, Plus, UserRound } from "lucide-react";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage } from "@/components/ui/breadcrumb";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent, SidebarGroupLabel, SidebarHeader,
  SidebarInset, SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider, SidebarRail, SidebarTrigger, useSidebar,
} from "@/components/ui/sidebar";
import type { Session } from "@/lib/portal";

export function BrandMark() {
  return <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-primary text-primary-foreground group-data-[collapsible=icon]:size-6 group-data-[collapsible=icon]:rounded-md">
    <Activity className="size-5 group-data-[collapsible=icon]:size-4" aria-hidden="true" />
  </span>;
}

const centerCollapsedItems = "group-data-[collapsible=icon]:items-center";

function PortalSidebar({ session, view, logout }: { session: Session; view: string; logout: () => void }) {
  const { isMobile, setOpenMobile } = useSidebar();
  const closeMenu = () => setOpenMobile(false);
  const title = session.gitlab ? "Cvičebné skupiny" : "Prehľad analýz";
  const secondaryTitle = session.gitlab ? "Môj profil" : "Nová analýza";
  const name = session.gitlab?.name ?? "Učiteľský účet";
  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("");
  const homeActive = Boolean(session.gitlab) && view === "";
  const profileActive = view === "me";
  const newActive = !session.gitlab && (view === "new" || view === "prepare");
  return <Sidebar collapsible="icon" aria-label="Navigácia portálu MAiS">
    <SidebarHeader className="p-3 group-data-[collapsible=icon]:px-0">
      <SidebarMenu className={centerCollapsedItems}>
        <SidebarMenuItem>
          <SidebarMenuButton size="lg" asChild tooltip="MAiS" className="gap-3 px-2">
            <a href="#/" onClick={closeMenu} aria-label="MAiS, úvodná stránka">
              <BrandMark />
              <span className="grid min-w-0 flex-1 text-left leading-tight group-data-[collapsible=icon]:hidden">
                <strong className="text-[0.975rem] font-semibold tracking-tight">MAiS</strong>
                <span className="mt-0.5 truncate text-xs text-muted-foreground">Dynamická analýza</span>
              </span>
            </a>
          </SidebarMenuButton>
        </SidebarMenuItem>
      </SidebarMenu>
    </SidebarHeader>
    <SidebarContent className="px-1 group-data-[collapsible=icon]:px-0">
      <SidebarGroup className="group-data-[collapsible=icon]:px-0">
        <SidebarGroupLabel>Pracovný priestor</SidebarGroupLabel>
        <SidebarGroupContent>
          <nav aria-label="Hlavná navigácia">
            <SidebarMenu className={centerCollapsedItems}>
              {session.gitlab && <SidebarMenuItem>
                <SidebarMenuButton size="lg" asChild isActive={homeActive} tooltip="Domov">
                  <a href="#/" onClick={closeMenu} aria-label="Domov" aria-current={homeActive ? "page" : undefined}>
                    <House aria-hidden="true" />
                    <span className="group-data-[collapsible=icon]:hidden">Domov</span>
                  </a>
                </SidebarMenuButton>
              </SidebarMenuItem>}
              <SidebarMenuItem>
                <SidebarMenuButton size="lg" asChild isActive={!homeActive && !profileActive && !newActive} tooltip={title}>
                  <a href={session.gitlab ? "#/course/groups" : "#/"} onClick={closeMenu} aria-label={title} aria-current={!homeActive && !profileActive && !newActive ? "page" : undefined}>
                    {session.gitlab ? <GraduationCap aria-hidden="true" /> : <LayoutGrid aria-hidden="true" />}
                    <span className="group-data-[collapsible=icon]:hidden">{title}</span>
                  </a>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton size="lg" asChild isActive={profileActive || newActive} tooltip={secondaryTitle}>
                  <a href={session.gitlab ? "#/me" : "#/new"} onClick={closeMenu} aria-label={secondaryTitle} aria-current={profileActive || newActive ? "page" : undefined}>
                    {session.gitlab ? <UserRound aria-hidden="true" /> : <Plus aria-hidden="true" />}
                    <span className="group-data-[collapsible=icon]:hidden">{secondaryTitle}</span>
                  </a>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </nav>
        </SidebarGroupContent>
      </SidebarGroup>
    </SidebarContent>
    <SidebarFooter className="border-t border-sidebar-border p-3 group-data-[collapsible=icon]:px-0">
      <SidebarMenu className={centerCollapsedItems}>
        <SidebarMenuItem>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <SidebarMenuButton size="lg" aria-label={`Účet: ${name}`}>
                <Avatar className="size-8 rounded-md group-data-[collapsible=icon]:size-6"><AvatarFallback className="rounded-md bg-sidebar-accent text-xs font-semibold group-data-[collapsible=icon]:text-[0.625rem]">{initials}</AvatarFallback></Avatar>
                <span className="grid min-w-0 flex-1 text-left leading-tight group-data-[collapsible=icon]:hidden">
                  <span className="truncate font-medium">{name}</span>
                  {session.gitlab && <span className="mt-0.5 truncate text-xs text-muted-foreground">{session.gitlab.username}</span>}
                </span>
                <ChevronsUpDown className="ml-auto group-data-[collapsible=icon]:hidden" aria-hidden="true" />
              </SidebarMenuButton>
            </DropdownMenuTrigger>
            <DropdownMenuContent side={isMobile ? "bottom" : "right"} align="end" sideOffset={8} className="min-w-48">
              <DropdownMenuLabel>{name}</DropdownMenuLabel>
              <DropdownMenuSeparator />
              <DropdownMenuItem onSelect={logout}><LogOut aria-hidden="true" />Odhlásiť sa</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </SidebarMenuItem>
      </SidebarMenu>
    </SidebarFooter>
    <SidebarRail aria-label="Prepnúť bočný panel z okraja" />
  </Sidebar>;
}

export function PortalShell({ session, route, view, logout, children }: {
  session: Session; route: string; view: string; logout: () => void; children: ReactNode;
}) {
  return <SidebarProvider style={{ "--sidebar-width": "15.5rem" } as CSSProperties}>
    <PortalSidebar session={session} view={view} logout={logout} />
    <SidebarInset className="min-w-0 bg-background">
      <header className="flex h-14 shrink-0 items-center gap-3 border-b bg-card px-4 sm:px-6">
        <SidebarTrigger aria-label="Prepnúť bočný panel" className="size-9" />
        <Separator orientation="vertical" className="!h-4" />
        <Breadcrumb><BreadcrumbList><BreadcrumbItem><BreadcrumbPage>Portál MAiS</BreadcrumbPage></BreadcrumbItem></BreadcrumbList></Breadcrumb>
        {session.fixture_only && <Badge variant="secondary" className="ml-auto">Vzorový režim</Badge>}
      </header>
      <div key={route} className="mx-auto flex w-full max-w-[75rem] min-w-0 flex-1 flex-col items-stretch gap-6 px-4 py-6 sm:px-7 md:py-9 lg:px-10">
        {children}
      </div>
    </SidebarInset>
  </SidebarProvider>;
}
